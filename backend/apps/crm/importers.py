"""商城 Excel 导出解析与 CRM 客户/线上订单批量导入。

当前按甲方提供的模板表头解析 ``.xlsx`` 工作簿：
- 每个非空数据行代表一笔线上订单；
- 以“用户名称”精确匹配商城账号，找不到时自动建档；
- 以“订单编号”全局去重并更新，同一文件中重复编号以最后一条有效行为准；
- 无法解析或缺少必需表头的工作簿整体拒绝，不写入任何数据；
- 无效数据行返回 Excel 行号和原因，其余有效行继续处理。
"""
import math
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from openpyxl import load_workbook
from openpyxl.utils.datetime import from_excel
from rest_framework.exceptions import ValidationError

from apps.accounts.audit import record_audit
from apps.accounts.models import AdminAuditLog

from .models import Customer, OnlineOrder

BUSINESS_ZONE = ZoneInfo("Asia/Shanghai")
MAX_IMPORT_ROWS = 50_000


class CrossSourceOrderConflict(Exception):
    """An Excel order number already belongs to an App-entered order."""

# Canonical field -> mall export column header.
COLUMN_HEADERS = {
    "mall_username": "用户名称",
    "real_name": "会员备注",
    "member_expires_on": "会员到期日",
    "member_saved_amount": "会员权益已省金额",
    "member_activity_count": "活动参与次数",
    "member_unwon_count": "未中奖次数",
    "order_number": "订单编号",
    "recipient_name": "收货人",
    "recipient_phone": "手机号",
    "shipping_address": "收货地址",
    "transaction_number": "交易单号",
    "courier_company": "快递公司",
    "tracking_number": "快递单号",
    "goods_info": "商品信息",
    "order_amount": "订单金额",
    "paid_amount": "实付金额",
    "order_status": "订单状态",
    "payment_status": "支付状态",
    "ordered_at": "下单时间",
}

# “序号”仅在商城导出中作为展示列；CRM 使用系统订单 ID 作为响应序号。
IGNORED_HEADERS = {"序号"}

REQUIRED_FIELDS = (
    "mall_username", "order_number", "goods_info", "order_amount", "paid_amount",
    "order_status", "payment_status", "ordered_at",
)
PROFILE_FIELDS = (
    "real_name", "member_expires_on", "member_saved_amount",
    "member_activity_count", "member_unwon_count",
)
OPTIONAL_ORDER_FIELDS = (
    "transaction_number", "recipient_name", "recipient_phone", "shipping_address",
    "courier_company", "tracking_number",
)
FIELD_MAX_LENGTHS = {
    "mall_username": 150,
    "order_number": 128,
    "order_status": 100,
    "payment_status": 100,
    "real_name": 100,
    "transaction_number": 128,
    "recipient_name": 100,
    "recipient_phone": 50,
    "courier_company": 100,
    "tracking_number": 128,
}

DATE_FORMATS = (
    "%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%Y年%m月%d日", "%Y%m%d",
)
DATETIME_FORMATS = (
    "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M",
    "%Y/%m/%d %H:%M:%S", "%Y/%m/%d %H:%M",
    "%Y.%m.%d %H:%M:%S", "%Y.%m.%d %H:%M",
    "%Y年%m月%d日 %H:%M:%S", "%Y年%m月%d日 %H:%M",
)


class WorkbookStructureError(Exception):
    """The uploaded file is unreadable or does not match the export template."""


class RowDataError(Exception):
    def __init__(self, field_name, message):
        super().__init__(message)
        self.field = field_name
        self.message = message


@dataclass
class ParsedRow:
    row_number: int
    order_number: str | None
    mall_username: str | None = None
    customer_values: dict = field(default_factory=dict)
    order_values: dict = field(default_factory=dict)
    error_field: str | None = None
    error_message: str | None = None


def _is_blank_value(value):
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ""
    return False


def _normalize_header(value):
    if value is None:
        return ""
    return str(value).replace("\ufeff", "").strip().replace("\r", "").replace("\n", "")


def _text_value(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value).upper()
    if isinstance(value, float):
        if math.isfinite(value) and value.is_integer():
            return str(int(value))
        return str(value).strip()
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return str(value).strip()


def _required_text(value, field_name, label):
    if _is_blank_value(value):
        raise RowDataError(field_name, f"{label}不能为空。")
    text = _text_value(value)
    max_length = FIELD_MAX_LENGTHS.get(field_name)
    if max_length and len(text) > max_length:
        raise RowDataError(field_name, f"{label}不能超过 {max_length} 个字符。")
    return text


def _optional_text(value, field_name, label):
    if _is_blank_value(value):
        return None
    text = _text_value(value)
    max_length = FIELD_MAX_LENGTHS.get(field_name)
    if max_length and len(text) > max_length:
        raise RowDataError(field_name, f"{label}不能超过 {max_length} 个字符。")
    return text


def _parse_decimal_value(value, field_name, label, *, required=True):
    if _is_blank_value(value):
        if required:
            raise RowDataError(field_name, f"{label}不能为空。")
        return None
    if isinstance(value, bool):
        raise RowDataError(field_name, f"{label}格式不正确。")
    if isinstance(value, (int, float, Decimal)):
        if isinstance(value, float) and not math.isfinite(value):
            raise RowDataError(field_name, f"{label}格式不正确。")
        decimal_value = Decimal(str(value))
    else:
        text = str(value).strip()
        for token in (",", "¥", "￥", "元", " "):
            text = text.replace(token, "")
        if not text:
            if required:
                raise RowDataError(field_name, f"{label}不能为空。")
            return None
        try:
            decimal_value = Decimal(text)
        except (InvalidOperation, ValueError) as exc:
            raise RowDataError(field_name, f"{label}格式不正确。") from exc
    if not decimal_value.is_finite():
        raise RowDataError(field_name, f"{label}格式不正确。")
    if decimal_value < 0:
        raise RowDataError(field_name, f"{label}不能为负数。")
    if abs(decimal_value) > Decimal("9999999999.99"):
        raise RowDataError(field_name, f"{label}超出允许范围。")
    try:
        quantized = decimal_value.quantize(Decimal("0.01"))
    except InvalidOperation as exc:
        raise RowDataError(field_name, f"{label}格式不正确。") from exc
    if decimal_value != quantized:
        raise RowDataError(field_name, f"{label}最多保留两位小数。")
    return quantized


def _parse_int_value(value, field_name, label, *, required=False):
    if _is_blank_value(value):
        if required:
            raise RowDataError(field_name, f"{label}不能为空。")
        return None
    if isinstance(value, bool):
        raise RowDataError(field_name, f"{label}格式不正确。")
    if isinstance(value, int):
        parsed = value
    elif isinstance(value, float):
        if not math.isfinite(value) or not value.is_integer():
            raise RowDataError(field_name, f"{label}必须为非负整数。")
        parsed = int(value)
    elif isinstance(value, Decimal):
        if not value.is_finite() or value != value.to_integral_value():
            raise RowDataError(field_name, f"{label}必须为非负整数。")
        parsed = int(value)
    else:
        text = str(value).strip()
        try:
            decimal_value = Decimal(text)
        except (InvalidOperation, ValueError) as exc:
            raise RowDataError(field_name, f"{label}必须为非负整数。") from exc
        if not decimal_value.is_finite() or decimal_value != decimal_value.to_integral_value():
            raise RowDataError(field_name, f"{label}必须为非负整数。")
        parsed = int(decimal_value)
    if parsed < 0:
        raise RowDataError(field_name, f"{label}不能为负数。")
    if parsed > 2147483647:
        raise RowDataError(field_name, f"{label}超出允许范围。")
    return parsed


def _parse_datetime_text(text):
    normalized = text.strip()
    if not normalized:
        return None
    try:
        return datetime.fromisoformat(normalized.replace("Z", "+00:00"))
    except ValueError:
        pass
    for fmt in DATETIME_FORMATS:
        try:
            return datetime.strptime(normalized, fmt)
        except ValueError:
            continue
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(normalized, fmt)
        except ValueError:
            continue
    return None


def _parse_ordered_at(value, field_name, epoch):
    if _is_blank_value(value):
        raise RowDataError(field_name, "下单时间不能为空。")
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, date):
        parsed = datetime.combine(value, time.min)
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        if not math.isfinite(float(value)):
            raise RowDataError(field_name, "下单时间格式不正确。")
        try:
            converted = from_excel(value, epoch)
        except (ValueError, OverflowError, TypeError) as exc:
            raise RowDataError(field_name, "下单时间格式不正确。") from exc
        if isinstance(converted, datetime):
            parsed = converted
        elif isinstance(converted, date):
            parsed = datetime.combine(converted, time.min)
        else:
            raise RowDataError(field_name, "下单时间格式不正确。")
    else:
        parsed = _parse_datetime_text(str(value))
        if parsed is None:
            raise RowDataError(field_name, "下单时间格式不正确。")
    if timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed, BUSINESS_ZONE)
    return parsed


def _parse_date_value(value, field_name, epoch):
    if _is_blank_value(value):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if not math.isfinite(float(value)):
            raise RowDataError(field_name, "会员到期日格式不正确。")
        try:
            converted = from_excel(value, epoch)
        except (ValueError, OverflowError, TypeError) as exc:
            raise RowDataError(field_name, "会员到期日格式不正确。") from exc
        if isinstance(converted, datetime):
            return converted.date()
        if isinstance(converted, date):
            return converted
        raise RowDataError(field_name, "会员到期日格式不正确。")
    normalized = str(value).strip()
    try:
        return datetime.fromisoformat(normalized).date()
    except ValueError:
        pass
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(normalized, fmt).date()
        except ValueError:
            continue
    for fmt in DATETIME_FORMATS:
        try:
            return datetime.strptime(normalized, fmt).date()
        except ValueError:
            continue
    raise RowDataError(field_name, "会员到期日格式不正确。")


def _parse_status(value, field_name, label):
    """Keep the source's detailed status text instead of collapsing it into a category."""
    return _required_text(value, field_name, label)


def _column_value(raw_row, columns, field_name):
    index = columns.get(field_name)
    if index is None or index >= len(raw_row):
        return None, False
    return raw_row[index], True


def _parse_row(raw_row, row_number, columns, epoch):
    order_raw, _ = _column_value(raw_row, columns, "order_number")
    order_number_for_error = None
    if not _is_blank_value(order_raw):
        order_number_for_error = _text_value(order_raw)

    parsed = ParsedRow(row_number=row_number, order_number=order_number_for_error)
    try:
        username_raw, _ = _column_value(raw_row, columns, "mall_username")
        parsed.mall_username = _required_text(username_raw, "mall_username", "用户名称")

        parsed.order_number = _required_text(order_raw, "order_number", "订单编号")
        order_values = {"order_number": parsed.order_number}

        goods_raw, _ = _column_value(raw_row, columns, "goods_info")
        order_values["goods_info"] = _required_text(goods_raw, "goods_info", "商品信息")

        amount_raw, _ = _column_value(raw_row, columns, "order_amount")
        order_values["order_amount"] = _parse_decimal_value(
            amount_raw, "order_amount", "订单金额", required=True,
        )
        paid_raw, _ = _column_value(raw_row, columns, "paid_amount")
        order_values["paid_amount"] = _parse_decimal_value(
            paid_raw, "paid_amount", "实付金额", required=True,
        )

        status_raw, _ = _column_value(raw_row, columns, "order_status")
        order_values["order_status"] = _parse_status(
            status_raw, "order_status", "订单状态",
        )
        payment_raw, _ = _column_value(raw_row, columns, "payment_status")
        order_values["payment_status"] = _parse_status(
            payment_raw, "payment_status", "支付状态",
        )

        ordered_raw, _ = _column_value(raw_row, columns, "ordered_at")
        order_values["ordered_at"] = _parse_ordered_at(
            ordered_raw, "ordered_at", epoch,
        )

        for field_name in OPTIONAL_ORDER_FIELDS:
            if field_name not in columns:
                continue
            raw_value, _ = _column_value(raw_row, columns, field_name)
            label = COLUMN_HEADERS[field_name]
            order_values[field_name] = _optional_text(raw_value, field_name, label)
        parsed.order_values = order_values

        customer_values = {}
        for field_name in PROFILE_FIELDS:
            if field_name not in columns:
                continue
            raw_value, _ = _column_value(raw_row, columns, field_name)
            if field_name == "real_name":
                customer_values[field_name] = _optional_text(raw_value, field_name, "会员备注")
            elif field_name == "member_expires_on":
                customer_values[field_name] = _parse_date_value(
                    raw_value, field_name, epoch,
                )
            elif field_name == "member_saved_amount":
                customer_values[field_name] = _parse_decimal_value(
                    raw_value, field_name, "会员权益已省金额", required=False,
                )
            elif field_name == "member_activity_count":
                customer_values[field_name] = _parse_int_value(
                    raw_value, field_name, "活动参与次数",
                )
            elif field_name == "member_unwon_count":
                customer_values[field_name] = _parse_int_value(
                    raw_value, field_name, "未中奖次数",
                )
        parsed.customer_values = customer_values
        parsed.order_number = order_values["order_number"]
    except RowDataError as exc:
        parsed.error_field = exc.field
        parsed.error_message = exc.message
        parsed.order_number = order_number_for_error
    return parsed


def parse_workbook(uploaded_file):
    """Stream and validate one bounded workbook, returning parsed nonblank rows."""
    size = getattr(uploaded_file, "size", None)
    if size == 0:
        raise WorkbookStructureError("上传文件为空，请选择商城导出的 Excel 文件。")
    if size is not None and size > settings.CRM_IMPORT_MAX_FILE_BYTES:
        limit_mib = settings.CRM_IMPORT_MAX_FILE_BYTES // (1024 * 1024)
        raise WorkbookStructureError(f"文件不能超过 {limit_mib} MiB。")

    try:
        uploaded_file.seek(0)
        workbook = load_workbook(uploaded_file, read_only=True, data_only=True)
    except Exception as exc:
        raise WorkbookStructureError(
            "无法解析工作簿，请上传商城导出的有效 Excel（.xlsx）文件。"
        ) from exc
    try:
        if not workbook.worksheets:
            raise WorkbookStructureError("工作簿不包含工作表，无法导入。")
        sheet = workbook.active or workbook.worksheets[0]
        epoch = workbook.epoch
        try:
            rows = iter(sheet.iter_rows(values_only=True))
            header_row = next(rows)
        except StopIteration as exc:
            raise WorkbookStructureError("工作簿为空，缺少商城导出模板表头。") from exc
        except Exception as exc:
            raise WorkbookStructureError("无法读取工作簿表头，文件可能已损坏。") from exc

        columns = {}
        for index, cell in enumerate(header_row):
            header = _normalize_header(cell)
            if not header:
                continue
            for field_name, expected in COLUMN_HEADERS.items():
                if header == expected and field_name not in columns:
                    columns[field_name] = index
                    break
        missing = [
            COLUMN_HEADERS[field_name]
            for field_name in REQUIRED_FIELDS
            if field_name not in columns
        ]
        if missing:
            raise WorkbookStructureError(
                "工作簿不符合商城导出模板，缺少必需列：" + "、".join(missing) + "。"
            )

        parsed_rows = []
        data_row_count = 0
        try:
            for row_number, raw_row in enumerate(rows, start=2):
                row_values = list(raw_row) if raw_row is not None else []
                if not any(not _is_blank_value(value) for value in row_values):
                    continue
                data_row_count += 1
                if data_row_count > MAX_IMPORT_ROWS:
                    raise WorkbookStructureError(
                        f"单次导入最多支持 {MAX_IMPORT_ROWS:,} 条非空数据行。"
                    )
                parsed_rows.append(_parse_row(row_values, row_number, columns, epoch))
        except WorkbookStructureError:
            raise
        except Exception as exc:
            raise WorkbookStructureError("无法读取工作簿内容，文件可能已损坏。") from exc
        return parsed_rows
    finally:
        workbook.close()


def _apply_valid_row(parsed, now):
    """Apply one winning valid row in its own transaction."""
    with transaction.atomic():
        existing_order = OnlineOrder.objects.select_for_update().filter(
            order_number=parsed.order_number,
        ).first()
        if existing_order is not None and existing_order.source == OnlineOrder.Source.APP_MANUAL:
            raise CrossSourceOrderConflict
        customer, customer_created = Customer.objects.get_or_create(
            mall_username=parsed.mall_username,
            defaults={
                **parsed.customer_values,
                "source": Customer.Source.MALL_IMPORT,
                "profile_imported_at": now,
            },
        )
        if not customer_created:
            update_fields = []
            for field_name, value in parsed.customer_values.items():
                # Empty source cells mean "not supplied" and preserve the prior
                # profile value; zero remains a real value and is still applied.
                if value is not None and getattr(customer, field_name) != value:
                    setattr(customer, field_name, value)
                    update_fields.append(field_name)
            customer.profile_imported_at = now
            update_fields.extend(["profile_imported_at", "updated_at"])
            customer.save(update_fields=list(dict.fromkeys(update_fields)))

        defaults = dict(parsed.order_values)
        defaults["customer"] = customer
        defaults["source"] = OnlineOrder.Source.MALL_IMPORT
        _order, order_created = OnlineOrder.objects.update_or_create(
            order_number=parsed.order_number,
            defaults=defaults,
        )
        return customer.pk, customer_created, order_created


def import_customers_and_orders(uploaded_file, *, actor):
    """Import a mall export and return counts plus row-level validation errors."""
    try:
        parsed_rows = parse_workbook(uploaded_file)
    except WorkbookStructureError as exc:
        raise ValidationError({"file": str(exc)}) from exc

    # 同一文件中重复订单编号以最后一条有效行的数据为准；无效行不参与覆盖。
    last_valid_index = {}
    for index, parsed in enumerate(parsed_rows):
        if parsed.error_field is None:
            last_valid_index[parsed.order_number] = index

    created_customer_ids = set()
    updated_customer_ids = set()
    created_orders = 0
    updated_orders = 0
    skipped_rows = 0
    row_errors = []
    now = timezone.now()

    for index, parsed in enumerate(parsed_rows):
        if parsed.error_field is not None:
            row_errors.append({
                "row": parsed.row_number,
                "order_number": parsed.order_number,
                "field": parsed.error_field,
                "message": parsed.error_message,
            })
            continue
        if last_valid_index.get(parsed.order_number) != index:
            skipped_rows += 1
            continue
        try:
            customer_id, customer_created, order_created = _apply_valid_row(parsed, now)
        except CrossSourceOrderConflict:
            row_errors.append({
                "row": parsed.row_number,
                "order_number": parsed.order_number,
                "field": "order_number",
                "message": "订单编号已属于 App 手工订单，本次未覆盖或转移该订单。",
            })
            continue
        except IntegrityError:
            row_errors.append({
                "row": parsed.row_number,
                "order_number": parsed.order_number,
                "field": "order_number",
                "message": "订单编号写入发生并发冲突，请重试导入。",
            })
            continue
        if customer_created:
            created_customer_ids.add(customer_id)
        elif customer_id not in created_customer_ids:
            updated_customer_ids.add(customer_id)
        if order_created:
            created_orders += 1
        else:
            updated_orders += 1

    result = {
        "total_rows": len(parsed_rows),
        "created_customers": len(created_customer_ids),
        "updated_customers": len(updated_customer_ids),
        "created_orders": created_orders,
        "updated_orders": updated_orders,
        "skipped_rows": skipped_rows,
        "row_errors": row_errors,
    }
    record_audit(
        actor=actor, module=AdminAuditLog.Module.CRM, action="import",
        object_type="crm_order_import", object_id="",
        after={
            "total_rows": result["total_rows"],
            "created_customers": result["created_customers"],
            "updated_customers": result["updated_customers"],
            "created_orders": result["created_orders"],
            "updated_orders": result["updated_orders"],
            "skipped_rows": result["skipped_rows"],
            "invalid_rows": len(row_errors),
        },
    )
    return result

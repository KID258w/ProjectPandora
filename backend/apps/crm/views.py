"""Web 管理端 CRM 客户与线上订单接口：沿用现有管理员认证、授权与审计规则。"""
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from apps.core.api import AdministratorAPIView, NoStoreMixin, StandardPagination, paginated_response

from .importers import import_customers_and_orders
from .models import Customer, OnlineOrder
from .serializers import (
    CustomerSerializer,
    CustomerUpdateInputSerializer,
    DeletedResultSerializer,
    ImportRequestSerializer,
    ImportResultSerializer,
    OrderSerializer,
    OrderUpdateInputSerializer,
)
from .services import (
    customer_data,
    delete_customer,
    delete_order,
    filtered_customers,
    filtered_orders,
    order_data,
    require_customer,
    require_order,
    update_customer,
    update_order,
)

CUSTOMER_TAG = "CRM 客户"
ORDER_TAG = "CRM 线上订单"

CUSTOMER_FILTER_PARAMETERS = [
    OpenApiParameter("keyword", str, required=False, description="匹配实名、商城用户名或关联订单收件手机号。"),
    OpenApiParameter("membership", str, required=False, description="all、member 或 non_member；member 包含已过期会员。"),
    OpenApiParameter("real_name", str, required=False, description="all、verified 或 unverified。"),
]
ORDER_FILTER_PARAMETERS = [
    OpenApiParameter("keyword", str, required=False, description="匹配订单编号、商品信息或交易单号。"),
    OpenApiParameter("order_status", str, required=False, description="normal 或 other；other 包含所有非正常及未映射的商城原始状态。订单响应仍返回原文。"),
    OpenApiParameter("payment_status", str, required=False, description="paid 或 unpaid 粗筛分组；订单响应仍返回商城原始支付状态。"),
    OpenApiParameter("amount_min", str, required=False, description="订单金额下限，含边界。"),
    OpenApiParameter("amount_max", str, required=False, description="订单金额上限，含边界。"),
    OpenApiParameter("ordered_from", str, required=False, description="下单时间起，ISO 8601 日期或时间，含边界。"),
    OpenApiParameter("ordered_to", str, required=False, description="下单时间止，ISO 8601 日期或时间，含边界。"),
]


class CRMAdminView(NoStoreMixin, AdministratorAPIView):
    """管理端 CRM 基类：禁止缓存含客户个人数据的响应。"""


class CustomerListView(CRMAdminView):
    serializer_class = CustomerSerializer
    pagination_class = StandardPagination

    @extend_schema(
        tags=[CUSTOMER_TAG], summary="查询 CRM 客户列表",
        description="默认已实名客户优先，再按显示名、ID 稳定排序。",
        parameters=CUSTOMER_FILTER_PARAMETERS,
        responses=CustomerSerializer(many=True),
    )
    def get(self, request):
        queryset = filtered_customers(
            request.query_params,
            Customer.objects.filter(source=Customer.Source.MALL_IMPORT),
            order_source=OnlineOrder.Source.MALL_IMPORT,
        )
        return paginated_response(
            self, request, queryset,
            lambda rows: CustomerSerializer(
                [customer_data(row) for row in rows], many=True,
            ).data,
        )


class CustomerDetailView(CRMAdminView):
    serializer_class = CustomerSerializer

    @extend_schema(tags=[CUSTOMER_TAG], summary="读取 CRM 客户详情", responses=CustomerSerializer)
    def get(self, request, customer_id):
        customer = require_customer(customer_id, source=Customer.Source.MALL_IMPORT)
        return Response(CustomerSerializer(customer_data(customer)).data)

    @extend_schema(
        tags=[CUSTOMER_TAG], summary="修改 CRM 客户资料",
        description="仅允许修改实名、会员到期日、已省金额、活动参与次数和未中奖次数；商城用户名不可通过此接口修改。",
        request=CustomerUpdateInputSerializer, responses=CustomerSerializer,
    )
    def patch(self, request, customer_id):
        customer = require_customer(customer_id, source=Customer.Source.MALL_IMPORT)
        serializer = CustomerUpdateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = update_customer(customer, serializer.validated_data, request.user)
        return Response(CustomerSerializer(customer_data(updated)).data)

    @extend_schema(
        tags=[CUSTOMER_TAG], summary="永久删除 CRM 客户",
        description="删除客户档案和其线上订单；共享线下业务仍有其他客户关联时保留。",
        responses=DeletedResultSerializer,
    )
    def delete(self, request, customer_id):
        customer = require_customer(customer_id, source=Customer.Source.MALL_IMPORT)
        delete_customer(customer, request.user)
        return Response({"deleted": True, "id": customer_id})


class CustomerOrderListView(CRMAdminView):
    serializer_class = OrderSerializer
    pagination_class = StandardPagination

    @extend_schema(
        tags=[ORDER_TAG], summary="查询指定客户的线上订单",
        parameters=ORDER_FILTER_PARAMETERS,
        responses=OrderSerializer(many=True),
    )
    def get(self, request, customer_id):
        customer = require_customer(customer_id, source=Customer.Source.MALL_IMPORT)
        queryset = filtered_orders(
            request.query_params,
            customer.online_orders.filter(source=OnlineOrder.Source.MALL_IMPORT).select_related("customer"),
        )
        return paginated_response(
            self, request, queryset,
            lambda rows: OrderSerializer([order_data(row) for row in rows], many=True).data,
        )


class OrderDetailView(CRMAdminView):
    serializer_class = OrderSerializer

    @extend_schema(tags=[ORDER_TAG], summary="读取线上订单详情", responses=OrderSerializer)
    def get(self, request, order_id):
        order = require_order(order_id, source=OnlineOrder.Source.MALL_IMPORT)
        return Response(OrderSerializer(order_data(order)).data)

    @extend_schema(
        tags=[ORDER_TAG], summary="修改线上订单",
        request=OrderUpdateInputSerializer, responses=OrderSerializer,
    )
    def patch(self, request, order_id):
        order = require_order(order_id, source=OnlineOrder.Source.MALL_IMPORT)
        serializer = OrderUpdateInputSerializer(instance=order, data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = update_order(order, serializer.validated_data, request.user)
        return Response(OrderSerializer(order_data(updated)).data)

    @extend_schema(
        tags=[ORDER_TAG], summary="永久删除线上订单",
        responses=DeletedResultSerializer,
    )
    def delete(self, request, order_id):
        order = require_order(order_id, source=OnlineOrder.Source.MALL_IMPORT)
        delete_order(order, request.user)
        return Response({"deleted": True, "id": order_id})


class OrderImportView(CRMAdminView):
    serializer_class = ImportRequestSerializer
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(
        tags=[ORDER_TAG], summary="导入商城客户与线上订单 Excel",
        description=(
            "上传商城导出的 .xlsx 模板文件。按用户名称匹配或建立客户，按订单编号新增或更新订单；"
            "同一文件重复订单编号以最后一条有效行为准。无效行按 Excel 行号返回原因，"
            "无法解析或不符合模板结构的工作簿整体返回 400。单次最多 50,000 条非空数据行，"
            "文件大小上限由 CRM_IMPORT_MAX_FILE_BYTES 配置，默认 100 MiB。"
        ),
        request=ImportRequestSerializer,
        responses=ImportResultSerializer,
    )
    def post(self, request):
        serializer = ImportRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = import_customers_and_orders(
            serializer.validated_data["file"], actor=request.user,
        )
        return Response(result)

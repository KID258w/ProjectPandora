# Issue #73 商城 Excel 导入实际样本核验记录

- 日期：2026-12-25
- 样本：`线上商城订单导入测试数据_6客户20订单_生活化数据版.xlsx`
- 仓库测试夹具：`backend/apps/crm/test_data/mall_export_6_customers_20_orders.xlsx`
- 核验代码：`apps.crm.importers.parse_workbook` / `import_customers_and_orders`
- 自动化回归：`backend/apps/crm/tests.py::ImportApiTests::test_life_sample_import_matches_six_customers_and_twenty_orders`

## 样本结构

- 工作表：1 个（示例工作表名可不固定，取活动工作表）
- 表头共 20 列，按列名映射，不依赖列顺序：
  `序号`、`用户名称`、`会员到期日`、`会员备注`、`会员权益已省金额`、`活动参与次数`、`未中奖次数`、`订单编号`、`收货人`、`手机号`、`收货地址`、`交易单号`、`快递公司`、`快递单号`、`商品信息`、`订单金额`、`实付金额`、`订单状态`、`下单时间`、`支付状态`
- 实际有效数据：20 条非空数据行，6 个不同用户名称；文件末尾存在 317 行格式化空行，解析器按空行跳过且不计入 `total_rows`
- 表头顺序与模板存在差异（如“会员到期日”在“会员备注”前、“下单时间”在“支付状态”前），解析正常

## 实际值核验

### 订单状态（保留原文）

样本出现的值：

`已完成`、`售后中`、`待发货`、`已收货`、`待付款`、`已退款`、`已关闭`、`已取消`、`已发货`、`退款成功`

按当前筛选分组：

- `normal`（正常）：`已完成`、`待发货`、`已收货`、`待付款`、`已发货`
- `other`（其它状态）：`售后中`、`已退款`、`已关闭`、`已取消`、`退款成功`

### 支付状态（保留原文）

样本出现的值：

`已支付`、`支付成功`、`待支付`、`已退款`、`未支付`、`未付款`、`已付款`

按当前筛选分组：

- `paid`：`已支付`、`支付成功`、`已付款`
- `unpaid`：`待支付`、`已退款`、`未支付`、`未付款`

### 日期与金额

- 下单时间：`YYYY-MM-DD HH:MM:SS` 文本（也兼容 Excel 日期单元格）
- 会员到期日：`YYYY-MM-DD` 文本
- 订单金额/实付金额：包含整数（如 `398`）、小数（如 `169.9`、`199.99`）和 `0`；`0` 作为有效金额保存为 `0.00`
- 会员权益已省金额：包含小数（如 `286.5`、`690.75`）

### 会员资料空值行为

样本只在每个客户的首条订单行填写会员资料，后续同一客户订单行会员列为空：

- `lin_jiayi88` 首行实名/到期日/已省金额/活动参与次数/未中奖次数均导入，后续 3 行空值不覆盖已有资料
- `chen_hr86`、`zhou_yq78`、`xuzimo_2000` 同样保留首行资料
- `zheng_yx7` 有到期日、已省金额、活动次数但无“会员备注”，实名保持为空
- `sun_my092` 无任何会员资料，对应字段保持为空

## 导入结果

首次导入：

```json
{
  "total_rows": 20,
  "created_customers": 6,
  "updated_customers": 0,
  "created_orders": 20,
  "updated_orders": 0,
  "skipped_rows": 0,
  "row_errors": []
}
```

重复导入同一文件：

```json
{
  "total_rows": 20,
  "created_customers": 0,
  "updated_customers": 6,
  "created_orders": 0,
  "updated_orders": 20,
  "skipped_rows": 0,
  "row_errors": []
}
```

客户与订单分布：

| 用户名称 | 实名 | 会员到期日 | 订单数 |
| --- | --- | --- | ---: |
| `lin_jiayi88` | 林嘉怡 | 2027-12-31 | 4 |
| `chen_hr86` | 陈浩然 | 2026-12-18 | 3 |
| `zhou_yq78` | 周雅琴 | 2026-12-17 | 3 |
| `sun_my092` | — | — | 3 |
| `zheng_yx7` | — | 2027-04-30 | 3 |
| `xuzimo_2000` | 许子墨 | 2028-06-30 | 4 |

筛选核验：

- `membership=member`：5 个客户（含已过期会员）
- `real_name=verified`：4 个客户
- 以 `chen_hr86` 为例：`order_status=normal` 2 笔，`order_status=other` 1 笔，`payment_status=unpaid` 2 笔

## 验证方式

```bash
cd backend
python -m pytest apps/crm/tests.py -q
```

自动化测试使用仓库内夹具 `backend/apps/crm/test_data/mall_export_6_customers_20_orders.xlsx`，覆盖首次导入、重复导入、会员空值保留、原始状态文本、筛选分组与客户/订单统计。

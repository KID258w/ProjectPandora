"""Status groups used by CRM filters; stored and displayed values stay raw."""

# Only positive/normal order statuses need an explicit allowlist. The "other"
# filter is the complement, so new and unmapped source statuses remain findable.
NORMAL_ORDER_STATUS_VALUES = {
    "正常",
    "normal",
    "已完成",
    "完成",
    "交易完成",
    "交易成功",
    "已发货",
    "已收货",
    "待发货",
    "待收货",
    "处理中",
    "待付款",
    "等待付款",
}

PAYMENT_STATUS_FILTER_GROUPS = {
    "已支付": "paid",
    "paid": "paid",
    "支付成功": "paid",
    "付款成功": "paid",
    "已付款": "paid",
    "未支付": "unpaid",
    "unpaid": "unpaid",
    "待支付": "unpaid",
    "未付款": "unpaid",
    "待付款": "unpaid",
    "等待付款": "unpaid",
    "支付失败": "unpaid",
    "失败": "unpaid",
    "已退款": "unpaid",
    "退款": "unpaid",
    "refunded": "unpaid",
}

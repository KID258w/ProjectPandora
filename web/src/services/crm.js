export const CUSTOMER_PAGE_SIZE = 20
export const ORDER_PAGE_SIZE = 10

const membershipLabels = { active: '有效会员', expired: '已过期会员', none: '非会员' }
const orderStatusLabels = { normal: '正常', abnormal: '异常' }
const paymentStatusLabels = { paid: '已支付', unpaid: '未支付' }

export function buildCustomerQuery(filters, page = 1, pageSize = CUSTOMER_PAGE_SIZE) {
  const params = {
    page,
    page_size: pageSize,
    membership: filters.membership || 'all',
    real_name: filters.real_name || 'all',
  }
  const keyword = String(filters.keyword || '').trim()
  if (keyword) params.keyword = keyword
  return params
}

export function buildOrderQuery(filters, page = 1, pageSize = ORDER_PAGE_SIZE) {
  const params = { page, page_size: pageSize }
  for (const field of ['keyword', 'order_status', 'payment_status', 'amount_min', 'amount_max', 'ordered_from', 'ordered_to']) {
    const value = String(filters[field] ?? '').trim()
    if (value) params[field] = value
  }
  return params
}

export function getOrderFilterError(filters) {
  const hasMin = filters.amount_min != null && String(filters.amount_min).trim() !== ''
  const hasMax = filters.amount_max != null && String(filters.amount_max).trim() !== ''
  const amountMin = hasMin ? Number(filters.amount_min) : null
  const amountMax = hasMax ? Number(filters.amount_max) : null
  if (amountMin !== null && (!Number.isFinite(amountMin) || amountMin < 0)) return '最低订单金额必须是非负数字。'
  if (amountMax !== null && (!Number.isFinite(amountMax) || amountMax < 0)) return '最高订单金额必须是非负数字。'
  if (amountMin !== null && amountMax !== null && amountMin > amountMax) return '最低订单金额不能高于最高订单金额。'
  if (filters.ordered_from && filters.ordered_to && filters.ordered_from > filters.ordered_to) return '下单开始日期不能晚于结束日期。'
  return ''
}

export function getMembershipLabel(status) {
  return membershipLabels[status] || '未知'
}

export function getOrderStatusLabel(status) {
  return orderStatusLabels[status] || status || '—'
}

export function getPaymentStatusLabel(status) {
  return paymentStatusLabels[status] || status || '—'
}

export function formatCrmDate(value, { dateOnly = false } = {}) {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return String(value)
  return new Intl.DateTimeFormat('zh-CN', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    ...(dateOnly ? {} : { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }),
  }).format(date)
}

export function formatCrmMoney(value) {
  if (value === null || value === undefined || value === '') return '—'
  const amount = Number(value)
  if (!Number.isFinite(amount)) return String(value)
  return `¥${amount.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
}

export function isSupportedImportFile(file) {
  return Boolean(file?.name?.toLowerCase().endsWith('.xlsx') && file.size > 0)
}

export function importCounts(result = {}) {
  return [
    { label: '数据行', value: Number(result.total_rows || 0) },
    { label: '新建客户', value: Number(result.created_customers || 0) },
    { label: '更新客户', value: Number(result.updated_customers || 0) },
    { label: '新建订单', value: Number(result.created_orders || 0) },
    { label: '更新订单', value: Number(result.updated_orders || 0) },
    { label: '重复跳过', value: Number(result.skipped_rows || 0) },
    { label: '无效行', value: Array.isArray(result.row_errors) ? result.row_errors.length : 0 },
  ]
}

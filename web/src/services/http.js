import axios from 'axios'

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
export const ACCESS_TOKEN_KEY = 'pandora_admin_access_token'
export const REFRESH_TOKEN_KEY = 'pandora_admin_refresh_token'

export const http = axios.create({
  baseURL: `${API_BASE_URL.replace(/\/$/, '')}/api/v1`,
  timeout: 10000,
  headers: {
    Accept: 'application/json',
    'Content-Type': 'application/json',
  },
})

http.interceptors.request.use((config) => {
  const accessToken = localStorage.getItem(ACCESS_TOKEN_KEY)
  if (accessToken) {
    config.headers.Authorization = `Bearer ${accessToken}`
  }
  if (typeof FormData !== 'undefined' && config.data instanceof FormData) {
    if (typeof config.headers.delete === 'function') config.headers.delete('Content-Type')
    else {
      delete config.headers['Content-Type']
      delete config.headers['content-type']
    }
  }
  return config
})

export function unwrapResponse(response) {
  return response.data?.data
}

export async function fetchAllPages(request, params = {}) {
  const results = []
  let page = 1
  let count = Infinity
  while (results.length < count) {
    const response = await request({ ...params, page, page_size: 100 })
    const pageData = unwrapResponse(response)
    results.push(...(pageData?.results ?? []))
    count = pageData?.count ?? results.length
    if (!pageData?.next) break
    page += 1
  }
  return results
}

export function getApiErrorMessage(error) {
  const body = error.response?.data
  const details = body?.data
  const fieldLabels = {
    is_active: '状态',
    business_role: '业务身份',
    department_id: '所属部门',
    team_id: '所属团队',
    username: '手机号',
    id_number: '身份证号',
    signed_date: '签订日期',
    start_date: '开始日期',
    end_date: '结束日期',
    main_attachment_id: '主合同文件',
    supplement_attachment_ids: '补充材料',
    display_name: '姓名',
    name: '名称',
    description: '说明',
    current_password: '当前密码',
    new_password: '新密码',
    new_password_confirm: '新密码确认',
    title: '事项标题',
    summary: '内容摘要',
    body: '事项正文',
    item_ids: '事项顺序',
    file: '附件',
    membership: '会员筛选',
    real_name: '会员备注（实名）',
    keyword: '关键词',
    order_number: '订单编号',
    order_status: '订单状态',
    payment_status: '支付状态',
    order_amount: '订单金额',
    paid_amount: '实付金额',
    ordered_at: '下单时间',
    amount_min: '最低订单金额',
    amount_max: '最高订单金额',
    ordered_from: '下单开始日期',
    ordered_to: '下单结束日期',
    member_expires_on: '会员到期日',
    member_saved_amount: '会员权益已省金额',
    member_activity_count: '活动参与次数',
    member_unwon_count: '未中奖次数',
    goods_info: '商品信息',
    transaction_number: '交易单号',
    recipient_name: '收货人',
    recipient_phone: '手机号',
    shipping_address: '收货地址',
    courier_company: '快递公司',
    tracking_number: '快递单号',
    reason: '下线原因',
    status: '事项状态',
    actor_id: '员工',
    page: '页码',
    page_size: '每页数量',
  }
  const fieldMessages = details && typeof details === 'object'
    ? Object.entries(details).flatMap(([field, messages]) => {
        const values = Array.isArray(messages) ? messages : [messages]
        const label = field === 'non_field_errors' ? '' : `${fieldLabels[field] || field}：`
        return values.map((message) => `${label}${message}`)
      })
    : []
  if (fieldMessages.length) return fieldMessages.join('；')
  return body?.message || details?.detail || error.message || '请求失败，请稍后重试。'
}

export const adminApi = {
  login: (credentials) => http.post('/admin/auth/token/', credentials),
  refresh: (refresh) => axios.post(`${API_BASE_URL.replace(/\/$/, '')}/api/v1/admin/auth/token/refresh/`, { refresh }, { timeout: 10000 }),
  me: () => http.get('/admin/me/'),
  departments: (params = {}) => http.get('/admin/departments/', { params: { page_size: 100, ...params } }),
  department: (id) => http.get(`/admin/departments/${id}/`),
  updateDepartment: (id, data) => http.patch(`/admin/departments/${id}/`, data),
  createDepartment: (data) => http.post('/admin/departments/', data),
  teams: (params = {}) => http.get('/admin/teams/', { params: { page_size: 100, ...params } }),
  team: (id) => http.get(`/admin/teams/${id}/`),
  updateTeam: (id, data) => http.patch(`/admin/teams/${id}/`, data),
  createTeam: (data) => http.post('/admin/teams/', data),
  users: (params = {}) => http.get('/admin/users/', { params: { page_size: 100, ...params } }),
  user: (id) => http.get(`/admin/users/${id}/`),
  updateUser: (id, data) => http.patch(`/admin/users/${id}/`, data),
  createUser: (data) => http.post('/admin/users/', data),
  recognizeEmployeeContract: (file, employeeId) => {
    const data = new FormData()
    data.append('file', file, file.name)
    if (employeeId != null) data.append('employee_id', String(employeeId))
    return http.post('/admin/employee-contract-recognition/', data, { timeout: 58000 })
  },
  employeeContracts: (userId) => http.get(`/admin/users/${userId}/contracts/`),
  createEmployeeContract: (userId, data) => http.post(`/admin/users/${userId}/contracts/`, data),
  updateEmployeeContract: (userId, contractId, data) => http.patch(`/admin/users/${userId}/contracts/${contractId}/`, data),
  employeeContractFilePreview: (userId, contractId, fileId) => http.get(
    `/admin/users/${userId}/contracts/${contractId}/files/${fileId}/preview-url/`,
  ),
  employeeContractFileDownload: (userId, contractId, fileId) => http.get(
    `/admin/users/${userId}/contracts/${contractId}/files/${fileId}/download-url/`,
  ),
  dashboard: () => http.get('/admin/dashboard/'),
  auditLogs: (params = {}) => http.get('/admin/audit-logs/', { params: { page_size: 100, ...params } }),
  appOperationLogs: (params = {}) => http.get('/admin/app-operation-logs/', { params }),
  appOperationLog: (id) => http.get(`/admin/app-operation-logs/${id}/`),
  crmCustomers: (params = {}) => http.get('/admin/crm/customers/', { params }),
  crmCustomer: (id) => http.get(`/admin/crm/customers/${id}/`),
  updateCrmCustomer: (id, data) => http.patch(`/admin/crm/customers/${id}/`, data),
  deleteCrmCustomer: (id) => http.delete(`/admin/crm/customers/${id}/`),
  crmOrders: (customerId, params = {}) => http.get(`/admin/crm/customers/${customerId}/orders/`, { params }),
  updateCrmOrder: (id, data) => http.patch(`/admin/crm/orders/${id}/`, data),
  deleteCrmOrder: (id) => http.delete(`/admin/crm/orders/${id}/`),
  importCrmExcel: (file) => {
    const data = new FormData()
    data.append('file', file, file.name)
    return http.post('/admin/crm/orders/import/', data, { timeout: 120000 })
  },
  companyItems: (params = {}) => http.get('/admin/company-items/', { params: { page_size: 100, ...params } }),
  companyItem: (id) => http.get(`/admin/company-items/${id}/`),
  createCompanyItem: (data) => http.post('/admin/company-items/', data),
  updateCompanyItem: (id, data) => http.patch(`/admin/company-items/${id}/`, data),
  createAttachmentUploadIntent: (data) => http.post('/admin/attachments/upload-intents/', data),
  completeAttachmentUpload: (id) => http.post(`/admin/attachments/${id}/complete/`, null, { timeout: 12000 }),
  attachmentDownloadUrl: (id) => http.get(`/admin/attachments/${id}/download-url/`),
  publishCompanyItem: (id, data = {}) => http.post(`/admin/company-items/${id}/publish/`, data),
  offlineCompanyItem: (id, data = {}) => http.post(`/admin/company-items/${id}/offline/`, data),
  orderCompanyItems: (itemIds) => http.put('/admin/company-items/order/', { item_ids: itemIds }),
}

let refreshPromise
http.interceptors.response.use((response) => response, async (error) => {
  const request = error.config
  if (error.response?.status !== 401 || !request || request._retry || request.url?.includes('/auth/token')) {
    return Promise.reject(error)
  }
  const refreshToken = localStorage.getItem(REFRESH_TOKEN_KEY)
  if (!refreshToken) {
    localStorage.removeItem(ACCESS_TOKEN_KEY)
    return Promise.reject(error)
  }
  request._retry = true
  try {
    refreshPromise ??= adminApi.refresh(refreshToken).then((response) => response.data.data.access).finally(() => { refreshPromise = null })
    const accessToken = await refreshPromise
    localStorage.setItem(ACCESS_TOKEN_KEY, accessToken)
    request.headers.Authorization = `Bearer ${accessToken}`
    return http(request)
  } catch (refreshError) {
    localStorage.removeItem(ACCESS_TOKEN_KEY)
    localStorage.removeItem(REFRESH_TOKEN_KEY)
    window.dispatchEvent(new Event('pandora:auth-expired'))
    return Promise.reject(refreshError)
  }
})

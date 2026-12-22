<script setup>
import { computed, h, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { adminApi, getApiErrorMessage, unwrapResponse } from '../services/http'
import {
  CUSTOMER_PAGE_SIZE, ORDER_PAGE_SIZE, MAX_IMPORT_FILE_BYTES, MAX_IMPORT_ROWS,
  buildCustomerQuery, buildOrderQuery, formatCrmDate,
  formatCrmMoney, getMembershipLabel, getOrderFilterError, getOrderStatusLabel,
  getPaymentStatusLabel, importCounts, isSupportedImportFile,
} from '../services/crm'

const customers = ref([])
const customerTotal = ref(0)
const customerPage = ref(1)
const customerLoading = ref(false)
const customerFilters = reactive({ keyword: '', membership: 'all', real_name: 'all' })

const detailVisible = ref(false)
const detailLoading = ref(false)
const detailCustomer = ref(null)
const detailCustomerId = ref(null)
const orders = ref([])
const orderTotal = ref(0)
const orderPage = ref(1)
const orderLoading = ref(false)
const orderFilters = reactive({
  keyword: '', order_status: '', payment_status: '', amount_min: '', amount_max: '', ordered_from: '', ordered_to: '',
})

const customerEditorVisible = ref(false)
const customerFormRef = ref()
const customerSaving = ref(false)
const customerForm = reactive({
  real_name: '', member_expires_on: '', member_saved_amount: null, member_activity_count: null, member_unwon_count: null,
})
const customerRules = {
  member_saved_amount: [{ validator: (_rule, value, callback) => value == null || value === '' || Number(value) >= 0 ? callback() : callback(new Error('金额不能为负数')), trigger: 'blur' }],
  member_activity_count: [{ validator: validateCount('活动参与次数'), trigger: 'blur' }],
  member_unwon_count: [{ validator: validateCount('未中奖次数'), trigger: 'blur' }],
}

const orderEditorVisible = ref(false)
const orderFormRef = ref()
const orderSaving = ref(false)
const editingOrderId = ref(null)
const orderForm = reactive(emptyOrderForm())
const orderRules = {
  order_number: [{ required: true, whitespace: true, message: '请填写订单编号', trigger: 'blur' }],
  goods_info: [{ required: true, whitespace: true, message: '请填写商品信息', trigger: 'blur' }],
  order_amount: [{ validator: validateNonNegative('订单金额'), trigger: 'blur' }],
  paid_amount: [{ validator: validateNonNegative('实付金额'), trigger: 'blur' }],
  order_status: [{ required: true, whitespace: true, message: '请输入订单状态', trigger: 'blur' }],
  payment_status: [{ required: true, whitespace: true, message: '请输入支付状态', trigger: 'blur' }],
  ordered_at: [{ required: true, message: '请选择下单时间', trigger: 'change' }],
}

const importDialogVisible = ref(false)
const importLoading = ref(false)
const importFile = ref(null)
const importError = ref('')
const importResult = ref(null)
const importInput = ref()
const importResultCounts = computed(() => importResult.value ? importCounts(importResult.value) : [])

function validateCount(label) {
  return (_rule, value, callback) => {
    if (value == null || value === '') return callback()
    if (!Number.isInteger(Number(value)) || Number(value) < 0) return callback(new Error(`${label}须为非负整数`))
    callback()
  }
}

function validateNonNegative(label) {
  return (_rule, value, callback) => {
    if (value === '' || value == null || !Number.isFinite(Number(value)) || Number(value) < 0) {
      return callback(new Error(`${label}须为非负数字`))
    }
    callback()
  }
}

function emptyOrderForm() {
  return {
    order_number: '', recipient_name: '', recipient_phone: '', shipping_address: '', transaction_number: '',
    courier_company: '', tracking_number: '', goods_info: '', order_amount: '', paid_amount: '',
    order_status: '', payment_status: '', ordered_at: '',
  }
}

function toShanghaiDateTimeInput(value) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
  }).formatToParts(date)
  const part = (type) => parts.find((item) => item.type === type)?.value || '00'
  return `${part('year')}-${part('month')}-${part('day')}T${part('hour')}:${part('minute')}:${part('second')}`
}

function withShanghaiOffset(value) {
  return value && !/[+-]\d\d:\d\d$|Z$/.test(value) ? `${value}+08:00` : value
}

async function loadCustomers() {
  customerLoading.value = true
  try {
    const response = await adminApi.crmCustomers(buildCustomerQuery(customerFilters, customerPage.value))
    const data = unwrapResponse(response) || {}
    customers.value = data.results || []
    customerTotal.value = Number(data.count || 0)
    if (customers.value.length === 0 && customerPage.value > 1) {
      customerPage.value -= 1
      await loadCustomers()
    }
  } catch (error) {
    ElMessage.error(getApiErrorMessage(error))
  } finally {
    customerLoading.value = false
  }
}

function applyCustomerFilters() {
  customerPage.value = 1
  loadCustomers()
}

function clearCustomerFilters() {
  Object.assign(customerFilters, { keyword: '', membership: 'all', real_name: 'all' })
  applyCustomerFilters()
}

async function loadCustomerDetail(id) {
  detailLoading.value = true
  try {
    const response = await adminApi.crmCustomer(id)
    detailCustomer.value = unwrapResponse(response)
  } catch (error) {
    ElMessage.error(getApiErrorMessage(error))
  } finally {
    detailLoading.value = false
  }
}

async function loadOrders(page = orderPage.value) {
  if (!detailCustomerId.value) return
  const filterError = getOrderFilterError(orderFilters)
  if (filterError) {
    ElMessage.warning(filterError)
    return
  }
  orderPage.value = page
  orderLoading.value = true
  try {
    const response = await adminApi.crmOrders(
      detailCustomerId.value,
      buildOrderQuery(orderFilters, orderPage.value),
    )
    const data = unwrapResponse(response) || {}
    orders.value = data.results || []
    orderTotal.value = Number(data.count || 0)
    if (!orders.value.length && orderPage.value > 1) await loadOrders(orderPage.value - 1)
  } catch (error) {
    ElMessage.error(getApiErrorMessage(error))
  } finally {
    orderLoading.value = false
  }
}

async function openCustomer(row) {
  detailCustomerId.value = row.id
  detailCustomer.value = null
  orders.value = []
  orderPage.value = 1
  Object.assign(orderFilters, { keyword: '', order_status: '', payment_status: '', amount_min: '', amount_max: '', ordered_from: '', ordered_to: '' })
  detailVisible.value = true
  await Promise.all([loadCustomerDetail(row.id), loadOrders(1)])
}

function openCustomerEditor() {
  Object.assign(customerForm, {
    real_name: detailCustomer.value?.real_name || '',
    member_expires_on: detailCustomer.value?.member_expires_on || '',
    member_saved_amount: detailCustomer.value?.member_saved_amount == null ? null : Number(detailCustomer.value.member_saved_amount),
    member_activity_count: detailCustomer.value?.member_activity_count ?? null,
    member_unwon_count: detailCustomer.value?.member_unwon_count ?? null,
  })
  customerEditorVisible.value = true
}

async function saveCustomer() {
  if (!customerFormRef.value || !detailCustomerId.value) return
  try { await customerFormRef.value.validate() } catch { return }
  customerSaving.value = true
  try {
    const payload = {
      real_name: customerForm.real_name.trim() || null,
      member_expires_on: customerForm.member_expires_on || null,
      member_saved_amount: customerForm.member_saved_amount === '' ? null : customerForm.member_saved_amount,
      member_activity_count: customerForm.member_activity_count === '' ? null : customerForm.member_activity_count,
      member_unwon_count: customerForm.member_unwon_count === '' ? null : customerForm.member_unwon_count,
    }
    const response = await adminApi.updateCrmCustomer(detailCustomerId.value, payload)
    detailCustomer.value = unwrapResponse(response)
    customerEditorVisible.value = false
    ElMessage.success('客户资料已保存')
    await loadCustomers()
  } catch (error) {
    ElMessage.error(getApiErrorMessage(error))
  } finally {
    customerSaving.value = false
  }
}

async function deleteCustomer() {
  if (!detailCustomer.value) return
  const name = detailCustomer.value.display_name || detailCustomer.value.mall_username
  try {
    await ElMessageBox.confirm(
      customerDeletePrompt(name),
      '删除客户档案',
      {
        customClass: 'company-item-action-dialog company-item-action-dialog--crm-delete',
        modalClass: 'operation-feedback-mask',
        confirmButtonText: '永久删除客户',
        cancelButtonText: '保留客户',
        confirmButtonClass: 'company-item-action__confirm',
        cancelButtonClass: 'company-item-action__cancel',
        showClose: false,
        closeOnClickModal: false,
        closeOnPressEscape: true,
        lockScroll: true,
      },
    )
    await adminApi.deleteCrmCustomer(detailCustomerId.value)
    ElMessage.success('客户档案及关联数据已删除')
    detailVisible.value = false
    detailCustomer.value = null
    await loadCustomers()
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') ElMessage.error(getApiErrorMessage(error))
  }
}

function customerDeletePrompt(name) {
  const entries = ['客户档案', '全部线上订单', '全部跟进记录', '该客户关联的线下业务明细']
  return h('div', { class: 'company-item-action company-item-action--crm-delete' }, [
    h('div', { class: 'company-item-action__heading' }, [
      h('span', { class: 'company-item-action__icon', 'aria-hidden': 'true' }, '!'),
      h('div', { class: 'company-item-action__heading-copy' }, [
        h('p', { class: 'company-item-action__eyebrow' }, '永久操作 · 无法撤销'),
        h('h2', { class: 'company-item-action__title' }, '确定删除这个客户？'),
      ]),
    ]),
    h('div', { class: 'company-item-action__item crm-customer-delete__customer' }, [
      h('span', '客户档案'),
      h('strong', name),
    ]),
    h('div', { class: 'crm-customer-delete__scope' }, [
      h('p', '以下内容将一并永久删除'),
      h('ul', entries.map((entry) => h('li', [
        h('span', { class: 'crm-customer-delete__dot', 'aria-hidden': 'true' }),
        h('span', entry),
      ]))),
    ]),
    h('div', { class: 'company-item-action__note crm-customer-delete__note' }, [
      h('span', { 'aria-hidden': 'true' }, 'i'),
      h('p', '共享线下业务如果还关联其他客户，会保留业务记录和其他客户的明细。'),
    ]),
  ])
}

function openOrderEditor(order) {
  editingOrderId.value = order.id
  Object.assign(orderForm, {
    order_number: order.order_number || '', recipient_name: order.recipient_name || '', recipient_phone: order.recipient_phone || '',
    shipping_address: order.shipping_address || '', transaction_number: order.transaction_number || '',
    courier_company: order.courier_company || '', tracking_number: order.tracking_number || '', goods_info: order.goods_info || '',
    order_amount: order.order_amount, paid_amount: order.paid_amount, order_status: order.order_status,
    payment_status: order.payment_status, ordered_at: toShanghaiDateTimeInput(order.ordered_at),
  })
  orderEditorVisible.value = true
}

async function saveOrder() {
  if (!orderFormRef.value || !editingOrderId.value) return
  try { await orderFormRef.value.validate() } catch { return }
  orderSaving.value = true
  const payload = {
    ...orderForm,
    order_number: orderForm.order_number.trim(),
    goods_info: orderForm.goods_info.trim(),
    order_amount: String(orderForm.order_amount),
    paid_amount: String(orderForm.paid_amount),
    ordered_at: withShanghaiOffset(orderForm.ordered_at),
  }
  for (const field of ['recipient_name', 'recipient_phone', 'shipping_address', 'transaction_number', 'courier_company', 'tracking_number']) {
    payload[field] = String(orderForm[field] || '').trim() || null
  }
  try {
    await adminApi.updateCrmOrder(editingOrderId.value, payload)
    orderEditorVisible.value = false
    ElMessage.success('订单已保存')
    await loadOrders(orderPage.value)
  } catch (error) {
    ElMessage.error(getApiErrorMessage(error))
  } finally {
    orderSaving.value = false
  }
}

async function deleteOrder(order) {
  try {
    await ElMessageBox.confirm(
      `确定删除订单“${order.order_number}”吗？仅删除此线上订单，不会删除客户档案或其他订单。`,
      '删除线上订单',
      { type: 'warning', confirmButtonText: '确认删除', cancelButtonText: '取消' },
    )
    await adminApi.deleteCrmOrder(order.id)
    ElMessage.success('线上订单已删除')
    await loadOrders(orderPage.value)
  } catch (error) {
    if (error !== 'cancel' && error !== 'close') ElMessage.error(getApiErrorMessage(error))
  }
}

function openImportDialog() {
  importFile.value = null
  importError.value = ''
  importResult.value = null
  importDialogVisible.value = true
}

function selectImportFile(event) {
  const file = event.target.files?.[0] || null
  event.target.value = ''
  importError.value = ''
  importResult.value = null
  if (!file) return
  if (!file.size) {
    importFile.value = null
    importError.value = '所选文件为空，请重新选择。'
    return
  }
  if (file.size > MAX_IMPORT_FILE_BYTES) {
    importFile.value = null
    importError.value = `文件不能超过 ${MAX_IMPORT_FILE_BYTES / 1024 / 1024} MiB。`
    return
  }
  if (!isSupportedImportFile(file)) {
    importFile.value = null
    importError.value = '请选择有效的 .xlsx 工作簿；旧式 .xls 文件无法解析。'
    return
  }
  importFile.value = file
}

async function submitImport() {
  if (!importFile.value) {
    importError.value = '请先选择商城导出的 .xlsx 文件。'
    return
  }
  importLoading.value = true
  importError.value = ''
  try {
    const response = await adminApi.importCrmExcel(importFile.value)
    importResult.value = unwrapResponse(response)
    importFile.value = null
    await loadCustomers()
    ElMessage.success('Excel 导入处理完成，请核对下方统计和无效行。')
  } catch (error) {
    importError.value = getApiErrorMessage(error)
  } finally {
    importLoading.value = false
  }
}

onMounted(loadCustomers)
</script>

<template>
  <section class="crm-page">
    <div class="page-heading">
      <div>
        <p class="eyebrow">CUSTOMER RELATIONSHIP MANAGEMENT</p>
        <h1>客户信息查看</h1>
        <p class="page-description">查看商城客户会员资料与线上订单；客户档案通过商城 Excel 导入建立。</p>
      </div>
      <el-button type="primary" @click="openImportDialog"><span class="button-plus">＋</span>导入商城 Excel</el-button>
    </div>

    <el-card class="data-card crm-customer-card" shadow="never">
      <div class="table-toolbar crm-toolbar">
        <div><h2>客户列表</h2><p>已实名客户优先；搜索支持实名、商城用户名及订单收件手机号。</p></div>
        <div class="crm-customer-filters">
          <el-input v-model="customerFilters.keyword" clearable class="crm-keyword" placeholder="姓名 / 商城用户名 / 手机号" @keyup.enter="applyCustomerFilters" />
          <el-select v-model="customerFilters.membership" class="crm-select" aria-label="会员筛选">
            <el-option label="全部会员状态" value="all" /><el-option label="会员（含已过期）" value="member" /><el-option label="非会员" value="non_member" />
          </el-select>
          <el-select v-model="customerFilters.real_name" class="crm-select" aria-label="实名筛选">
            <el-option label="全部实名状态" value="all" /><el-option label="已实名" value="verified" /><el-option label="未实名" value="unverified" />
          </el-select>
          <el-button type="primary" :loading="customerLoading" @click="applyCustomerFilters">查询</el-button>
          <el-button @click="clearCustomerFilters">清除</el-button>
        </div>
      </div>

      <el-table v-loading="customerLoading" :data="customers" class="admin-table crm-customer-table" row-key="id" @row-click="openCustomer">
        <el-table-column label="客户" min-width="190">
          <template #default="{ row }"><div class="crm-customer-name"><strong>{{ row.display_name || row.mall_username }}</strong><span>{{ row.real_name ? `商城用户名：${row.mall_username}` : '尚未填写实名' }}</span></div></template>
        </el-table-column>
        <el-table-column label="会员状态" width="130">
          <template #default="{ row }"><el-tag :type="row.membership_status === 'active' ? 'success' : row.membership_status === 'expired' ? 'warning' : 'info'" effect="light">{{ getMembershipLabel(row.membership_status) }}</el-tag></template>
        </el-table-column>
        <el-table-column label="会员到期日" width="140"><template #default="{ row }">{{ formatCrmDate(row.member_expires_on, { dateOnly: true }) }}</template></el-table-column>
        <el-table-column label="活动参与" width="110"><template #default="{ row }">{{ row.member_activity_count ?? '—' }}</template></el-table-column>
        <el-table-column label="会员已省" width="130"><template #default="{ row }">{{ formatCrmMoney(row.member_saved_amount) }}</template></el-table-column>
        <el-table-column label="操作" width="110" fixed="right"><template #default="{ row }"><el-button link type="primary" @click.stop="openCustomer(row)">查看档案</el-button></template></el-table-column>
        <template #empty><el-empty description="暂无客户记录；可导入商城 Excel 建立客户档案" :image-size="92" /></template>
      </el-table>

      <div class="crm-pagination"><el-pagination v-model:current-page="customerPage" :page-size="CUSTOMER_PAGE_SIZE" :total="customerTotal" layout="total, prev, pager, next, jumper" @current-change="loadCustomers" /></div>
    </el-card>

    <el-drawer v-model="detailVisible" direction="rtl" size="min(1080px, 96vw)" :title="detailCustomer?.display_name || '客户档案'" class="crm-detail-drawer">
      <div v-loading="detailLoading" class="crm-detail-content">
        <template v-if="detailCustomer">
          <div class="crm-detail-actions">
            <span>商城用户名：<strong>{{ detailCustomer.mall_username }}</strong></span>
            <div><el-button @click="openCustomerEditor">编辑客户资料</el-button><el-button type="danger" plain @click="deleteCustomer">删除客户</el-button></div>
          </div>
          <el-card class="crm-profile-card" shadow="never">
            <div class="crm-section-heading"><div><h2>商城会员资料</h2><p>会员备注按需求映射为客户实名。</p></div><el-tag :type="detailCustomer.membership_status === 'active' ? 'success' : detailCustomer.membership_status === 'expired' ? 'warning' : 'info'">{{ getMembershipLabel(detailCustomer.membership_status) }}</el-tag></div>
            <el-descriptions :column="2" border>
              <el-descriptions-item label="用户名称">{{ detailCustomer.mall_username }}</el-descriptions-item>
              <el-descriptions-item label="真实姓名（会员备注）">{{ detailCustomer.real_name || '未实名' }}</el-descriptions-item>
              <el-descriptions-item label="会员到期日">{{ formatCrmDate(detailCustomer.member_expires_on, { dateOnly: true }) }}</el-descriptions-item>
              <el-descriptions-item label="会员权益已省金额">{{ formatCrmMoney(detailCustomer.member_saved_amount) }}</el-descriptions-item>
              <el-descriptions-item label="活动参与次数">{{ detailCustomer.member_activity_count ?? '—' }}</el-descriptions-item>
              <el-descriptions-item label="未中奖次数">{{ detailCustomer.member_unwon_count ?? '—' }}</el-descriptions-item>
              <el-descriptions-item label="商城资料最近同步">{{ formatCrmDate(detailCustomer.profile_imported_at) }}</el-descriptions-item>
            </el-descriptions>
          </el-card>

          <el-card class="crm-orders-card" shadow="never">
            <div class="crm-section-heading"><div><h2>线上订单</h2><p>订单金额与下单日期筛选边界均包含。</p></div><span class="crm-order-total">{{ orderTotal }} 笔</span></div>
            <div class="crm-order-filters">
              <el-input v-model="orderFilters.keyword" clearable class="crm-order-keyword" placeholder="订单编号 / 商品 / 交易单号" @keyup.enter="loadOrders(1)" />
              <el-select v-model="orderFilters.order_status" clearable class="crm-select" placeholder="全部订单状态"><el-option label="正常" value="normal" /><el-option label="其它状态" value="other" /></el-select>
              <el-select v-model="orderFilters.payment_status" clearable class="crm-select" placeholder="全部支付状态"><el-option label="已支付" value="paid" /><el-option label="未支付" value="unpaid" /></el-select>
              <el-input v-model="orderFilters.amount_min" class="crm-amount" inputmode="decimal" placeholder="最低金额" />
              <span class="crm-range-separator">至</span>
              <el-input v-model="orderFilters.amount_max" class="crm-amount" inputmode="decimal" placeholder="最高金额" />
              <el-date-picker v-model="orderFilters.ordered_from" type="date" value-format="YYYY-MM-DD" class="crm-date" placeholder="开始日期" />
              <el-date-picker v-model="orderFilters.ordered_to" type="date" value-format="YYYY-MM-DD" class="crm-date" placeholder="结束日期" />
              <el-button type="primary" :loading="orderLoading" @click="loadOrders(1)">筛选</el-button>
              <el-button @click="Object.assign(orderFilters, { keyword: '', order_status: '', payment_status: '', amount_min: '', amount_max: '', ordered_from: '', ordered_to: '' }); loadOrders(1)">清除</el-button>
            </div>
            <el-table v-loading="orderLoading" :data="orders" class="admin-table crm-order-table" row-key="id">
              <el-table-column prop="id" label="序号" width="75" />
              <el-table-column label="订单编号" min-width="175" show-overflow-tooltip><template #default="{ row }"><strong class="crm-order-number">{{ row.order_number }}</strong></template></el-table-column>
              <el-table-column prop="goods_info" label="商品信息" min-width="170" show-overflow-tooltip />
              <el-table-column prop="transaction_number" label="交易单号" min-width="150" show-overflow-tooltip />
              <el-table-column label="收货信息" min-width="190" show-overflow-tooltip><template #default="{ row }">{{ [row.recipient_name, row.recipient_phone, row.shipping_address].filter(Boolean).join(' · ') || '—' }}</template></el-table-column>
              <el-table-column label="物流信息" min-width="170" show-overflow-tooltip><template #default="{ row }">{{ [row.courier_company, row.tracking_number].filter(Boolean).join(' · ') || '—' }}</template></el-table-column>
              <el-table-column label="金额 / 实付" width="165"><template #default="{ row }"><div class="crm-money-cell"><strong>{{ formatCrmMoney(row.order_amount) }}</strong><span>实付 {{ formatCrmMoney(row.paid_amount) }}</span></div></template></el-table-column>
              <el-table-column label="订单状态" min-width="125" show-overflow-tooltip><template #default="{ row }"><el-tag type="info" effect="light">{{ getOrderStatusLabel(row.order_status) }}</el-tag></template></el-table-column>
              <el-table-column label="支付状态" min-width="125" show-overflow-tooltip><template #default="{ row }"><el-tag type="info" effect="light">{{ getPaymentStatusLabel(row.payment_status) }}</el-tag></template></el-table-column>
              <el-table-column label="下单时间" width="155"><template #default="{ row }">{{ formatCrmDate(row.ordered_at) }}</template></el-table-column>
              <el-table-column label="操作" width="130" fixed="right"><template #default="{ row }"><div class="crm-row-actions"><el-button link type="primary" @click="openOrderEditor(row)">编辑</el-button><el-button link type="danger" @click="deleteOrder(row)">删除</el-button></div></template></el-table-column>
              <template #empty><el-empty description="暂无符合条件的线上订单" :image-size="80" /></template>
            </el-table>
            <div class="crm-pagination"><el-pagination v-model:current-page="orderPage" :page-size="ORDER_PAGE_SIZE" :total="orderTotal" layout="total, prev, pager, next, jumper" @current-change="loadOrders" /></div>
          </el-card>
        </template>
        <el-empty v-else-if="!detailLoading" description="暂时无法读取客户档案" />
      </div>
    </el-drawer>

    <el-dialog v-model="customerEditorVisible" title="编辑客户资料" width="min(560px, 94vw)" append-to-body>
      <p class="crm-dialog-hint">商城用户名由导入数据维护，不能在这里更改。后续 Excel 导入会按最新会员资料更新这些字段。</p>
      <el-form ref="customerFormRef" :model="customerForm" :rules="customerRules" label-position="top">
        <el-form-item label="真实姓名（会员备注）" prop="real_name"><el-input v-model="customerForm.real_name" maxlength="100" clearable /></el-form-item>
        <el-form-item label="会员到期日" prop="member_expires_on"><el-date-picker v-model="customerForm.member_expires_on" type="date" value-format="YYYY-MM-DD" placeholder="选择日期" class="crm-form-full" clearable /></el-form-item>
        <div class="crm-form-grid">
          <el-form-item label="会员权益已省金额" prop="member_saved_amount"><el-input-number v-model="customerForm.member_saved_amount" :min="0" :precision="2" :step="1" controls-position="right" class="crm-form-full" /></el-form-item>
          <el-form-item label="活动参与次数" prop="member_activity_count"><el-input-number v-model="customerForm.member_activity_count" :min="0" :precision="0" :step="1" controls-position="right" class="crm-form-full" /></el-form-item>
          <el-form-item label="未中奖次数" prop="member_unwon_count"><el-input-number v-model="customerForm.member_unwon_count" :min="0" :precision="0" :step="1" controls-position="right" class="crm-form-full" /></el-form-item>
        </div>
      </el-form>
      <template #footer><el-button @click="customerEditorVisible = false">取消</el-button><el-button type="primary" :loading="customerSaving" @click="saveCustomer">保存资料</el-button></template>
    </el-dialog>

    <el-dialog v-model="orderEditorVisible" :title="`编辑订单 ${orderForm.order_number ? `· ${orderForm.order_number}` : ''}`" width="min(760px, 96vw)" append-to-body>
      <el-form ref="orderFormRef" :model="orderForm" :rules="orderRules" label-position="top" class="crm-order-form">
        <div class="crm-form-grid crm-order-grid">
          <el-form-item label="订单编号" prop="order_number"><el-input v-model="orderForm.order_number" maxlength="128" /></el-form-item>
          <el-form-item label="交易单号" prop="transaction_number"><el-input v-model="orderForm.transaction_number" maxlength="128" /></el-form-item>
          <el-form-item label="商品信息" prop="goods_info" class="crm-form-wide"><el-input v-model="orderForm.goods_info" type="textarea" :rows="2" /></el-form-item>
          <el-form-item label="订单金额" prop="order_amount"><el-input v-model="orderForm.order_amount" inputmode="decimal" /></el-form-item>
          <el-form-item label="实付金额" prop="paid_amount"><el-input v-model="orderForm.paid_amount" inputmode="decimal" /></el-form-item>
          <el-form-item label="订单状态（商城原始状态）" prop="order_status"><el-input v-model="orderForm.order_status" maxlength="100" placeholder="例如：已完成、售后中" /></el-form-item>
          <el-form-item label="支付状态（商城原始状态）" prop="payment_status"><el-input v-model="orderForm.payment_status" maxlength="100" placeholder="例如：已支付、已退款" /></el-form-item>
          <el-form-item label="下单时间" prop="ordered_at" class="crm-form-wide"><el-date-picker v-model="orderForm.ordered_at" type="datetime" value-format="YYYY-MM-DDTHH:mm:ss" class="crm-form-full" placeholder="选择北京时间" /></el-form-item>
          <el-form-item label="收货人" prop="recipient_name"><el-input v-model="orderForm.recipient_name" maxlength="100" /></el-form-item>
          <el-form-item label="手机号" prop="recipient_phone"><el-input v-model="orderForm.recipient_phone" maxlength="50" /></el-form-item>
          <el-form-item label="收货地址" prop="shipping_address" class="crm-form-wide"><el-input v-model="orderForm.shipping_address" type="textarea" :rows="2" /></el-form-item>
          <el-form-item label="快递公司" prop="courier_company"><el-input v-model="orderForm.courier_company" maxlength="100" /></el-form-item>
          <el-form-item label="快递单号" prop="tracking_number"><el-input v-model="orderForm.tracking_number" maxlength="128" /></el-form-item>
        </div>
      </el-form>
      <template #footer><el-button @click="orderEditorVisible = false">取消</el-button><el-button type="primary" :loading="orderSaving" @click="saveOrder">保存订单</el-button></template>
    </el-dialog>

    <el-dialog v-model="importDialogVisible" title="导入商城客户和线上订单" width="min(780px, 96vw)" append-to-body @closed="importFile = null">
      <div class="crm-import-intro"><el-alert title="上传商城导出的 .xlsx 文件" type="info" :closable="false" show-icon><template #default>每条有效数据行代表一笔线上订单。单次最多 {{ MAX_IMPORT_ROWS.toLocaleString('zh-CN') }} 条数据，文件最大 {{ MAX_IMPORT_FILE_BYTES / 1024 / 1024 }} MiB。系统按“用户名称”匹配或建立客户，按“订单编号”新增或更新订单。文件中重复订单编号以最后一条有效行为准；错误行会显示 Excel 行号和原因。</template></el-alert></div>
      <div class="crm-import-picker">
        <input ref="importInput" class="crm-hidden-file" type="file" accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" @change="selectImportFile">
        <el-button :disabled="importLoading" @click="importInput?.click()">选择 .xlsx 文件</el-button>
        <span>{{ importFile?.name || '尚未选择文件' }}</span>
      </div>
      <el-alert v-if="importError" class="crm-import-error" :title="importError" type="error" :closable="false" show-icon />
      <template v-if="importResult">
        <div class="crm-import-summary"><div v-for="item in importResultCounts" :key="item.label"><strong>{{ item.value }}</strong><span>{{ item.label }}</span></div></div>
        <el-alert v-if="importResult.row_errors?.length" class="crm-import-error" type="warning" :closable="false" show-icon>
          <template #title>部分数据行未导入，请根据行号和原因修正文件后重试</template>
          <el-table :data="importResult.row_errors" size="small" max-height="250" class="crm-import-error-table">
            <el-table-column prop="row" label="Excel 行号" width="105" />
            <el-table-column prop="order_number" label="订单编号" min-width="150"><template #default="{ row }">{{ row.order_number || '—' }}</template></el-table-column>
            <el-table-column prop="field" label="字段" width="130" />
            <el-table-column prop="message" label="原因" min-width="240" />
          </el-table>
        </el-alert>
        <el-alert v-else title="所有有效数据行均已处理，没有无效行。" type="success" :closable="false" show-icon />
      </template>
      <template #footer><el-button @click="importDialogVisible = false">关闭</el-button><el-button type="primary" :disabled="!importFile || importLoading" :loading="importLoading" @click="submitImport">开始导入</el-button></template>
    </el-dialog>
  </section>
</template>

<style scoped>
.crm-page { display: grid; gap: 18px; min-width: 0; }
.crm-customer-card { overflow: hidden; }
.crm-toolbar { align-items: flex-start; flex-wrap: wrap; }
.crm-customer-filters, .crm-order-filters { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }
.crm-keyword { width: 250px; }
.crm-select { width: 160px; }
.crm-customer-name { display: grid; gap: 4px; min-width: 0; }
.crm-customer-name strong, .crm-order-number { overflow-wrap: anywhere; color: #27354c; font-size: 13px; font-weight: 650; }
.crm-customer-name span { color: #8c96a8; font-size: 11px; }
.crm-pagination { display: flex; justify-content: flex-end; padding: 14px 20px; border-top: 1px solid #eff1f5; }
.crm-detail-content { display: grid; gap: 18px; padding: 0 2px 16px; }
.crm-detail-actions, .crm-section-heading { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 12px; }
.crm-detail-actions { color: #7f8a9e; font-size: 13px; }
.crm-detail-actions strong { color: #344158; }
.crm-section-heading { margin-bottom: 15px; }
.crm-section-heading h2 { margin: 0; color: #263249; font-size: 16px; font-weight: 650; }
.crm-section-heading p { margin: 5px 0 0; color: #929aac; font-size: 12px; }
.crm-profile-card, .crm-orders-card { border-color: #e8ebf1; border-radius: 10px; }
.crm-order-total { color: #8590a4; font-size: 13px; }
.crm-order-filters { margin-bottom: 14px; }
.crm-order-keyword { width: 220px; }
.crm-amount { width: 110px; }
.crm-range-separator { color: #8e98aa; font-size: 12px; }
.crm-date { width: 145px; }
.crm-order-table { min-width: 1550px; }
.crm-money-cell { display: grid; gap: 4px; }
.crm-money-cell strong { color: #263249; font-size: 12px; }
.crm-money-cell span { color: #8b95a7; font-size: 11px; }
.crm-row-actions { display: flex; align-items: center; gap: 5px; }
.crm-dialog-hint { margin: -8px 0 18px; color: #8b95a7; font-size: 12px; line-height: 1.6; }
.crm-form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0 16px; }
.crm-form-wide { grid-column: 1 / -1; }
.crm-form-full { width: 100%; }
.crm-import-intro { margin-bottom: 16px; }
.crm-import-picker { display: flex; align-items: center; gap: 12px; min-height: 46px; padding: 12px; border: 1px dashed #dce2ed; border-radius: 8px; background: #fafbfe; }
.crm-import-picker span { overflow-wrap: anywhere; color: #637089; font-size: 13px; }
.crm-hidden-file { display: none; }
.crm-import-error { margin-top: 14px; }
.crm-import-summary { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin: 16px 0; }
.crm-import-summary > div { display: grid; gap: 5px; padding: 12px; border: 1px solid #edf0f5; border-radius: 8px; background: #fbfcfe; }
.crm-import-summary strong { color: #263249; font-size: 20px; }
.crm-import-summary span { color: #8792a5; font-size: 11px; }
.crm-import-error-table { margin-top: 12px; }
@media (max-width: 760px) {
  .crm-customer-filters, .crm-order-filters { width: 100%; }
  .crm-keyword, .crm-order-keyword { flex: 1; min-width: 170px; }
  .crm-detail-actions > div { display: flex; flex-wrap: wrap; }
  .crm-form-grid { grid-template-columns: 1fr; }
  .crm-form-wide { grid-column: auto; }
  .crm-import-summary { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .crm-pagination { justify-content: center; overflow-x: auto; }
}
</style>

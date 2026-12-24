<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import axios from 'axios'
import { ElMessage } from 'element-plus'
import { adminApi, fetchAllPages, getApiErrorMessage, unwrapResponse } from '../services/http'
import { showOperationError } from '../services/feedback'
import EmployeeContractsDrawer from '../components/EmployeeContractsDrawer.vue'
import ContractLocalPreview from '../components/ContractLocalPreview.vue'
import { businessRoles, roleLabel } from '../data/accountManagementDemo'
import { getProfileFieldErrors, normalizeDisplayName, normalizeNationalId, validateDisplayName, validateNationalId, validatePhone } from '../utils/profileValidation'
import {
  CONTRACT_FILE_ACCEPT, MAX_SUPPLEMENT_FILES, contractDraftErrors, contractFileError,
  contractFileSizeLabel, supportsContractOcrFile, uploadContractFile,
} from '../services/employeeContracts'

const users = ref([])
const contractEmployee = ref(null)
const contractDrawerVisible = ref(false)
const departments = ref([])
const teams = ref([])
const searchText = ref('')
const filterRole = ref('')
const filterDepartment = ref('')
const filterTeam = ref('')
const filterActive = ref('')
const dialogVisible = ref(false)
const credentialsDialogVisible = ref(false)
const detailVisible = ref(false)
const editing = ref(false)
const detail = ref(null)
const initialCredentials = ref(null)
const loading = ref(false)
const submitting = ref(false)
const saving = ref(false)
const togglingUserIds = ref(new Set())
const formRef = ref()
const serverFieldErrors = reactive({ display_name: '', username: '', id_number: '' })
const form = reactive({ username: '', id_number: '', display_name: '', business_role: '', department_id: '', team_id: '' })
const createContract = reactive({ signed_date: '', start_date: '', end_date: '', main: null, supplements: [] })
const hasCreateContractInput = computed(() => Boolean(
  createContract.signed_date || createContract.start_date || createContract.end_date ||
  createContract.main || createContract.supplements.length,
))
const createContractErrors = ref({})
const contractSelectionError = ref('')
const contractRecognitionMessage = ref('')
const recognizingContract = ref(false)
const contractRecognitionPhase = ref('')
const contractRecognitionCanRetry = ref(false)
const contractPreviewFile = ref(null)
const contractPreviewVisible = ref(false)
const mainContractInput = ref(null)
const supplementContractInput = ref(null)
let createContractRecognitionRequest = 0
let createFieldEditVersions = { display_name: 0, username: 0, id_number: 0, signed_date: 0, start_date: 0, end_date: 0 }
const editForm = reactive({ business_role: '', department_id: '', team_id: '', is_active: true })
const isFounder = computed(() => form.business_role === 'founder')
const needsTeam = computed(() => ['team_leader', 'employee'].includes(form.business_role))
const availableTeams = computed(() => teams.value.filter((team) => team.department_id === form.department_id && team.is_active))
const availableDepartments = computed(() => departments.value.filter((department) => department.is_active))
const rows = computed(() => users.value.map((user) => ({
  ...user,
  department_name: user.department_name || departments.value.find((department) => department.id === user.department_id)?.name || '—',
  team_name: user.team_name || teams.value.find((team) => team.id === user.team_id)?.name || '—',
})))
const userRules = {
  username: [{ validator: (_rule, value, callback) => { const message = validatePhone(value); message ? callback(new Error(message)) : callback() }, trigger: 'blur' }],
  id_number: [{ validator: (_rule, value, callback) => { const message = validateNationalId(value); message ? callback(new Error(message)) : callback() }, trigger: 'blur' }],
  display_name: [{ validator: (_rule, value, callback) => { const message = validateDisplayName(value); message ? callback(new Error(message)) : callback() }, trigger: 'blur' }],
  business_role: [{ required: true, message: '请选择业务身份', trigger: 'change' }],
  department_id: [{ validator: (_rule, value, callback) => isFounder.value || value ? callback() : callback(new Error('请选择所属部门')), trigger: 'change' }],
  team_id: [{ validator: (_rule, value, callback) => !needsTeam.value || value ? callback() : callback(new Error('请选择所属团队')), trigger: 'change' }],
}

async function loadData() {
  loading.value = true
  try {
    const params = {}
    if (searchText.value.trim()) params.keyword = searchText.value.trim()
    if (filterRole.value) params.business_role = filterRole.value
    if (filterDepartment.value) params.department_id = filterDepartment.value
    if (filterTeam.value) params.team_id = filterTeam.value
    if (filterActive.value !== '') params.is_active = filterActive.value === 'active'
    const [userRows, departmentRows, teamRows] = await Promise.all([
      fetchAllPages((pageParams) => adminApi.users(pageParams), params),
      fetchAllPages((pageParams) => adminApi.departments(pageParams)),
      fetchAllPages((pageParams) => adminApi.teams(pageParams)),
    ])
    users.value = userRows; departments.value = departmentRows; teams.value = teamRows
  } catch (error) { ElMessage.error(getApiErrorMessage(error)) }
  finally { loading.value = false }
}
function resetCreateForm() {
  Object.assign(form, { username: '', id_number: '', display_name: '', business_role: '', department_id: '', team_id: '' })
  resetInitialContract()
  Object.assign(serverFieldErrors, { display_name: '', username: '', id_number: '' })
  formRef.value?.clearValidate()
}
function clearInitialContract() {
  createContractRecognitionRequest += 1
  Object.assign(createContract, { signed_date: '', start_date: '', end_date: '', main: null, supplements: [] })
  createContractErrors.value = {}
  contractSelectionError.value = ''
  contractRecognitionMessage.value = ''
  recognizingContract.value = false
  contractRecognitionPhase.value = ''
  contractRecognitionCanRetry.value = false
  contractPreviewVisible.value = false
  contractPreviewFile.value = null
}
function resetInitialContract() {
  clearInitialContract()
  createFieldEditVersions = { display_name: 0, username: 0, id_number: 0, signed_date: 0, start_date: 0, end_date: 0 }
}
function markCreateFieldEdited(field) {
  createFieldEditVersions[field] += 1
  if (['display_name', 'username', 'id_number'].includes(field)) clearServerFieldError(field)
  else delete createContractErrors.value[field]
}
function createContractUploader(entry) {
  return uploadContractFile(entry, {
    createIntent: async (payload) => unwrapResponse(await adminApi.createAttachmentUploadIntent(payload)),
    putFile: (url, file, headers, onBodySent, signal) => axios.put(url, file, {
      headers, timeout: 45000, withCredentials: false, signal,
      onUploadProgress: (event) => {
        if (event.loaded >= file.size) onBodySent?.()
      },
    }).catch(() => { throw new Error(`文件「${file.name}」上传失败，请重试。`) }),
    complete: (id) => adminApi.completeAttachmentUpload(id),
    pollConfirmation: true,
    onStage: (stage) => {
      if (entry !== createContract.main) return
      contractRecognitionPhase.value = stage
      contractRecognitionMessage.value = {
        preparing: '正在创建上传授权…',
        uploading: '正在将主合同上传到 COS…',
        confirming: '正在确认 COS 中的合同文件…',
      }[stage] || '正在处理合同文件…'
    },
  })
}
function markInitialContractDate(field) {
  markCreateFieldEdited(field)
}
function selectInitialContractFiles(event, isMain) {
  const files = Array.from(event.target.files)
  event.target.value = ''
  if (!files.length) return
  contractSelectionError.value = ''
  if (!isMain && createContract.supplements.length + files.length > MAX_SUPPLEMENT_FILES) {
    contractSelectionError.value = '补充材料最多添加 9 份。'
    return
  }
  for (const file of files) {
    const reason = contractFileError(file)
    if (reason) {
      contractSelectionError.value = `${file.name}：${reason}`
      return
    }
  }
  const entries = files.map((file) => ({ file, name: file.name, attachmentId: null }))
  if (isMain) {
    createContract.main = entries[0]
    createContractErrors.value = { ...createContractErrors.value }
    delete createContractErrors.value.main
    contractPreviewVisible.value = false
    recognizeInitialContract(entries[0])
  } else {
    createContract.supplements.push(...entries)
  }
}
async function recognizeInitialContract(entry) {
  const request = ++createContractRecognitionRequest
  const versions = { ...createFieldEditVersions }
  contractRecognitionCanRetry.value = false
  if (!supportsContractOcrFile(entry.file)) {
    recognizingContract.value = false
    contractRecognitionPhase.value = ''
    contractRecognitionMessage.value = '此文件格式支持归档，但不能自动识别；请手动填写员工信息和合同日期。'
    return
  }
  recognizingContract.value = true
  contractRecognitionPhase.value = 'recognizing'
  contractRecognitionMessage.value = '正在发送主合同到后端识别…'
  try {
    const response = unwrapResponse(await adminApi.recognizeEmployeeContract(entry.file))
    // Vue proxies entries stored in reactive state; the request counter is the reliable stale-response check.
    if (request !== createContractRecognitionRequest || !dialogVisible.value) return
    const fields = response?.recognized_fields || {}
    const fieldMapping = {
      display_name: (value) => value,
      username: (value) => value,
      id_number: (value) => normalizeNationalId(value),
      signed_date: (value) => value,
      start_date: (value) => value,
      end_date: (value) => value,
    }
    let filledFieldCount = 0
    for (const field of Object.keys(fieldMapping)) {
      const target = ['display_name', 'username', 'id_number'].includes(field) ? form : createContract
      if (fields[field] && createFieldEditVersions[field] === versions[field]) {
        target[field] = fieldMapping[field](fields[field])
        filledFieldCount += 1
        if (['signed_date', 'start_date', 'end_date'].includes(field)) delete createContractErrors.value[field]
      }
    }
    formRef.value?.clearValidate(['display_name', 'username', 'id_number'])
    contractRecognitionMessage.value = filledFieldCount
      ? `已自动填入 ${filledFieldCount} 项，请核对后提交。`
      : '没有识别到可填信息，请检查文件或手动填写。'
    contractRecognitionCanRetry.value = filledFieldCount === 0
  } catch (error) {
    if (request === createContractRecognitionRequest && dialogVisible.value) {
      contractRecognitionMessage.value = `合同识别失败：${getApiErrorMessage(error)} 可手动填写后继续。`
      contractRecognitionCanRetry.value = true
    }
  } finally {
    if (request === createContractRecognitionRequest) {
      recognizingContract.value = false
      contractRecognitionPhase.value = ''
    }
  }
}
function openInitialContractPreview(entry) {
  if (!entry?.file) return
  contractPreviewFile.value = entry.file
  contractPreviewVisible.value = true
}
function openCreate() { resetCreateForm(); initialCredentials.value = null; dialogVisible.value = true }
function openContracts(row) {
  contractEmployee.value = row
  contractDrawerVisible.value = true
}

function updateContractSummary(userId, expiringSoon) {
  const user = users.value.find(({ id }) => id === userId)
  if (user) user.contract_summary = { ...user.contract_summary, expiring_soon: expiringSoon }
}

function clearInitialCredentials() { initialCredentials.value = null }
function clearServerFieldError(field) { serverFieldErrors[field] = '' }
function getUnmappedCreateErrorMessage(error, mappedFieldErrors) {
  const responseBody = error.response?.data
  const details = responseBody?.data
  if (details && typeof details === 'object' && !Array.isArray(details)) {
    const unmappedDetails = Object.fromEntries(
      Object.entries(details).filter(([field]) => !(field in mappedFieldErrors)),
    )
    if (!Object.keys(unmappedDetails).length) return ''
    return getApiErrorMessage({
      ...error,
      response: {
        ...error.response,
        data: { ...responseBody, data: unmappedDetails },
      },
    })
  }
  return Object.keys(mappedFieldErrors).length ? '' : getApiErrorMessage(error)
}
async function createUser() {
  if (submitting.value || recognizingContract.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return
  const includesInitialContract = hasCreateContractInput.value
  if (includesInitialContract) {
    const errors = contractDraftErrors(createContract)
    createContractErrors.value = errors
    if (Object.keys(errors).length) return
  } else {
    createContractErrors.value = {}
  }
  const payload = {
    username: form.username.trim(),
    id_number: normalizeNationalId(form.id_number),
    display_name: normalizeDisplayName(form.display_name),
    business_role: form.business_role,
  }
  if (!isFounder.value) payload.department_id = form.department_id
  if (needsTeam.value) payload.team_id = form.team_id
  submitting.value = true
  createContractRecognitionRequest += 1
  try {
    if (includesInitialContract) {
      const mainAttachmentId = await createContractUploader(createContract.main)
      const supplementAttachmentIds = []
      for (const entry of createContract.supplements) {
        supplementAttachmentIds.push(await createContractUploader(entry))
      }
      payload.initial_contract = {
        signed_date: createContract.signed_date,
        start_date: createContract.start_date,
        end_date: createContract.end_date,
        main_attachment_id: mainAttachmentId,
        supplement_attachment_ids: supplementAttachmentIds,
      }
    }
    const created = unwrapResponse(await adminApi.createUser(payload))
    initialCredentials.value = { phone: created.username, password: created.initial_password }
    ElMessage.success(`已创建账号，直属上级：${created.manager_name ?? '无'}`)
    dialogVisible.value = false; credentialsDialogVisible.value = true; await loadData()
  } catch (error) {
    const mappedFieldErrors = getProfileFieldErrors(error)
    Object.assign(serverFieldErrors, { display_name: '', username: '', id_number: '', ...mappedFieldErrors })
    const unmappedErrorMessage = getUnmappedCreateErrorMessage(error, mappedFieldErrors)
    if (unmappedErrorMessage) showOperationError('员工账号未创建', unmappedErrorMessage)
  }
  finally { submitting.value = false }
}
async function openDetail(row) {
  try {
    const user = unwrapResponse(await adminApi.user(row.id))
    detail.value = { ...user, department_name: user.department_name || departments.value.find((item) => item.id === user.department_id)?.name || '—', team_name: user.team_name || teams.value.find((item) => item.id === user.team_id)?.name || '—' }
    detailVisible.value = true
  }
  catch (error) { ElMessage.error(getApiErrorMessage(error)) }
}
function openEdit(row) {
  detail.value = { ...row }
  Object.assign(editForm, { business_role: row.business_role, department_id: row.department_id ?? '', team_id: row.team_id ?? '', is_active: row.is_active })
  editing.value = true
}
const editNeedsTeam = computed(() => ['team_leader', 'employee'].includes(editForm.business_role))
const editTeams = computed(() => teams.value.filter((team) => team.is_active && team.department_id === editForm.department_id))
function editTeamLabel(id) { return teams.value.find((team) => team.id === id)?.name || '当前组织已停用' }
function editDepartmentLabel(id) { return departments.value.find((department) => department.id === id)?.name || '当前组织已停用' }
async function saveEdit() {
  if (saving.value || !detail.value) return
  const role = editForm.business_role
  if (role !== 'founder' && !editForm.department_id) { ElMessage.warning('请选择启用中的部门'); return }
  if (editNeedsTeam.value && !editForm.team_id) { ElMessage.warning('请选择启用中的团队'); return }
  const payload = { is_active: editForm.is_active }
  if (role !== detail.value.business_role) payload.business_role = role
  if ((editForm.department_id || null) !== (detail.value.department_id || null)) payload.department_id = editForm.department_id || null
  if ((editForm.team_id || null) !== (detail.value.team_id || null)) payload.team_id = editForm.team_id || null
  saving.value = true
  try {
    await adminApi.updateUser(detail.value.id, payload)
    ElMessage.success('员工管理信息已更新'); editing.value = false; detailVisible.value = false; await loadData()
  } catch (error) { showOperationError('员工信息未更改', getApiErrorMessage(error)) }
  finally { saving.value = false }
}
function setUserToggling(id, toggling) {
  const ids = new Set(togglingUserIds.value)
  if (toggling) ids.add(id)
  else ids.delete(id)
  togglingUserIds.value = ids
}
async function toggleUserActive(row, isActive) {
  if (togglingUserIds.value.has(row.id)) return
  setUserToggling(row.id, true)
  try {
    await adminApi.updateUser(row.id, { is_active: isActive })
    ElMessage.success(isActive ? '员工已启用' : '员工已停用')
  } catch (error) {
    showOperationError('员工状态未更改', getApiErrorMessage(error))
  } finally {
    await loadData()
    setUserToggling(row.id, false)
  }
}
watch(() => form.business_role, (role) => { if (role === 'founder') { form.department_id = ''; form.team_id = '' } else if (!['team_leader', 'employee'].includes(role)) form.team_id = '' })
watch(() => form.department_id, () => { if (form.team_id && !availableTeams.value.some((team) => team.id === form.team_id)) form.team_id = '' })
watch(() => editForm.business_role, (role) => { if (role === 'founder') { editForm.department_id = ''; editForm.team_id = '' } else if (!['team_leader', 'employee'].includes(role)) editForm.team_id = '' })
watch(() => editForm.department_id, () => { if (editForm.team_id && !editTeams.value.some((team) => team.id === editForm.team_id)) editForm.team_id = '' })
watch([filterRole, filterDepartment, filterTeam, filterActive], () => loadData())
onMounted(loadData)
</script>

<template>
  <section class="page-heading"><div><p class="eyebrow">PEOPLE & ACCESS</p><h1>员工管理</h1><p class="page-description">查看员工资料并调整业务身份、组织归属和启用状态。</p></div><el-button type="primary" @click="openCreate"><span class="button-plus">＋</span> 录入员工</el-button></section>
  <section class="summary-strip"><div><span>当前结果</span><strong>{{ users.length }}</strong></div><div><span>启用中</span><strong>{{ users.filter((user) => user.is_active).length }}</strong></div><div class="summary-note">个人资料与密码只读；身份、组织和状态由管理员维护</div></section>
  <el-card class="data-card" shadow="never"><div class="table-toolbar users-toolbar"><div><h2>员工账号</h2><p>共 {{ users.length }} 条匹配记录</p></div><div class="filter-controls"><el-input v-model="searchText" clearable placeholder="搜索姓名或手机号" class="user-search" @keyup.enter="loadData" @clear="loadData"/><el-select v-model="filterRole" clearable placeholder="全部身份" class="toolbar-select"><el-option v-for="role in businessRoles" :key="role.value" :label="role.label" :value="role.value"/></el-select><el-select v-model="filterDepartment" clearable placeholder="全部部门" class="toolbar-select"><el-option v-for="department in departments" :key="department.id" :label="department.name" :value="department.id"/></el-select><el-select v-model="filterTeam" clearable placeholder="全部团队" class="toolbar-select"><el-option v-for="team in teams" :key="team.id" :label="team.name" :value="team.id"/></el-select><el-select v-model="filterActive" clearable placeholder="全部状态" class="status-select"><el-option label="启用中" value="active"/><el-option label="已停用" value="inactive"/></el-select><el-button text :loading="loading" @click="loadData">筛选</el-button></div></div>
    <el-table v-loading="loading" :data="rows" class="admin-table users-table" empty-text="没有符合条件的员工"><el-table-column label="员工" min-width="205"><template #default="{ row }"><div class="user-primary"><span class="user-avatar">{{ row.display_name?.slice(0, 1) }}</span><span><span class="primary-cell">{{ row.display_name }}</span><span class="secondary-cell">{{ row.username }}</span></span></div></template></el-table-column><el-table-column label="身份证号" min-width="170"><template #default="{ row }">{{ row.id_number_masked ?? '—' }}</template></el-table-column><el-table-column label="业务身份" min-width="135"><template #default="{ row }"><el-tag class="role-tag" effect="plain">{{ roleLabel(row.business_role) }}</el-tag></template></el-table-column><el-table-column label="所属部门" min-width="145" prop="department_name"><template #default="{ row }">{{ row.department_name || '—' }}</template></el-table-column><el-table-column label="所属团队" min-width="145" prop="team_name"><template #default="{ row }">{{ row.team_name || '—' }}</template></el-table-column><el-table-column label="账号状态" width="135"><template #default="{ row }"><el-switch :model-value="row.is_active" :loading="togglingUserIds.has(row.id)" :disabled="togglingUserIds.has(row.id)" @change="(value) => toggleUserActive(row, value)"/><span class="switch-label">{{ row.is_active ? '启用' : '停用' }}</span></template></el-table-column><el-table-column label="操作" width="204" fixed="right" class-name="user-action-column">
      <template #default="{ row }">
        <div class="user-action-buttons">
          <el-button link type="primary" @click="openDetail(row)">详情</el-button>
          <el-button link type="primary" @click="openEdit(row)">调整</el-button>
          <el-badge is-dot :hidden="row.contract_summary?.expiring_soon !== true" class="contract-entry">
            <el-button link type="primary" :aria-label="row.contract_summary?.expiring_soon ? '合同（即将到期）' : '合同'"
                       @click="openContracts(row)">合同</el-button>
          </el-badge>
        </div>
      </template>
    </el-table-column></el-table><div class="table-footnote">身份证号仅显示脱敏值；员工姓名、手机号、身份证号和密码不允许在 Web 修改。</div></el-card>
  <employee-contracts-drawer v-if="contractEmployee" :key="contractEmployee.id"
                             v-model="contractDrawerVisible" :employee="contractEmployee"
                             @summary="updateContractSummary" />
  <el-dialog v-model="dialogVisible" title="录入员工" width="min(680px, 94vw)" destroy-on-close @closed="resetCreateForm">
    <p class="dialog-intro">选择业务身份后填写对应组织。直属上级由后端自动关联，不由表单提交。</p>
    <el-form ref="formRef" :model="form" :rules="userRules" label-position="top">
      <div class="form-grid">
        <el-form-item label="员工姓名" prop="display_name" :error="serverFieldErrors.display_name">
          <el-input v-model="form.display_name" maxlength="100" placeholder="请输入真实姓名"
                    @input="markCreateFieldEdited('display_name')" />
        </el-form-item>
        <el-form-item label="手机号" prop="username" :error="serverFieldErrors.username">
          <el-input v-model="form.username" type="tel" maxlength="32" autocomplete="tel"
                    placeholder="请输入 11 位手机号" @input="markCreateFieldEdited('username')" />
          <p class="field-hint">该手机号同时作为员工登录 App 的账号。</p>
        </el-form-item>
      </div>
      <el-form-item label="身份证号" prop="id_number" :error="serverFieldErrors.id_number">
        <el-input v-model="form.id_number" maxlength="64" autocomplete="off"
                  placeholder="请输入 18 位员工身份证号" @input="markCreateFieldEdited('id_number')" />
      </el-form-item>
      <el-form-item label="业务身份" prop="business_role">
        <el-select v-model="form.business_role" placeholder="请选择一种业务身份" class="full-width">
          <el-option v-for="role in businessRoles" :key="role.value" :label="role.label" :value="role.value" />
        </el-select>
      </el-form-item>
      <template v-if="!isFounder">
        <el-form-item label="所属部门" prop="department_id">
          <el-select v-model="form.department_id" placeholder="请选择部门" class="full-width">
            <el-option v-for="department in availableDepartments" :key="department.id" :label="department.name" :value="department.id" />
          </el-select>
        </el-form-item>
        <el-form-item v-if="needsTeam" label="所属团队" prop="team_id">
          <el-select v-model="form.team_id" :disabled="!form.department_id"
                     :placeholder="form.department_id ? '请选择团队' : '请先选择部门'" class="full-width">
            <el-option v-for="team in availableTeams" :key="team.id" :label="team.name" :value="team.id" />
          </el-select>
        </el-form-item>
      </template>
      <el-divider />
      <el-form-item label="首份合同">
        <el-button v-if="hasCreateContractInput" link type="danger" :disabled="submitting" @click="clearInitialContract">清空合同信息</el-button>
      </el-form-item>
      <p class="contract-form-hint">合同可留空；选择主合同后会自动识别并填入信息。</p>
      <div class="date-inputs">
          <el-form-item label="签订日期" :error="createContractErrors.signed_date">
            <el-date-picker v-model="createContract.signed_date" type="date" value-format="YYYY-MM-DD" :disabled="submitting"
                            placeholder="选择签订日期" @change="markInitialContractDate('signed_date')" />
          </el-form-item>
          <el-form-item label="开始日期" :error="createContractErrors.start_date">
            <el-date-picker v-model="createContract.start_date" type="date" value-format="YYYY-MM-DD" :disabled="submitting"
                            placeholder="选择开始日期" @change="markInitialContractDate('start_date')" />
          </el-form-item>
          <el-form-item label="结束日期" :error="createContractErrors.end_date">
            <el-date-picker v-model="createContract.end_date" type="date" value-format="YYYY-MM-DD" :disabled="submitting"
                            placeholder="选择结束日期" @change="markInitialContractDate('end_date')" />
          </el-form-item>
        </div>
        <el-form-item label="主合同文件" :error="createContractErrors.main">
          <div class="contract-file-picker">
            <div v-if="createContract.main" class="contract-file-row">
              <span>{{ createContract.main.name }}
                <small v-if="createContract.main">{{ contractFileSizeLabel(createContract.main) }}</small>
              </span>
              <el-button v-if="createContract.main?.file" link type="primary"
                         @click="openInitialContractPreview(createContract.main)">预览</el-button>
              <el-button v-if="contractRecognitionCanRetry && createContract.main?.file && supportsContractOcrFile(createContract.main.file) && !recognizingContract"
                         link type="primary" :disabled="submitting" @click="recognizeInitialContract(createContract.main)">重新识别</el-button>
            </div>
            <el-button :disabled="submitting" @click="mainContractInput?.click()">选择文件</el-button>
            <input ref="mainContractInput" type="file" hidden :accept="CONTRACT_FILE_ACCEPT" :disabled="submitting"
                   aria-label="选择主合同文件" @change="selectInitialContractFiles($event, true)" />
          </div>
        </el-form-item>
        <p v-if="contractRecognitionMessage" class="contract-form-hint" role="status">{{ contractRecognitionMessage }}</p>
        <el-form-item :label="`补充材料（${createContract.supplements.length}/9）`">
          <div class="contract-file-picker">
            <ul v-if="createContract.supplements.length" class="contract-file-list">
              <li v-for="(entry, index) in createContract.supplements" :key="index">
                <span>{{ entry.name }} <small>{{ contractFileSizeLabel(entry) }}</small></span>
                <span class="contract-file-actions">
                  <el-button v-if="entry.file" link type="primary" @click="openInitialContractPreview(entry)">预览</el-button>
                  <el-button link type="danger" :disabled="submitting" @click="createContract.supplements.splice(index, 1)">移除</el-button>
                </span>
              </li>
            </ul>
            <el-button :disabled="submitting || createContract.supplements.length >= MAX_SUPPLEMENT_FILES"
                       @click="supplementContractInput?.click()">选择文件</el-button>
            <input ref="supplementContractInput" type="file" multiple hidden :accept="CONTRACT_FILE_ACCEPT"
                   :disabled="submitting || createContract.supplements.length >= MAX_SUPPLEMENT_FILES"
                   aria-label="选择补充材料" @change="selectInitialContractFiles($event, false)" />
          </div>
        </el-form-item>
        <p class="contract-form-hint">支持 PDF、PNG、JPEG、TXT、DOC、DOCX、XLS、XLSX，单文件不超过 10 MiB；PDF 和图片可预览。</p>
      <el-alert v-if="contractSelectionError" :title="contractSelectionError" type="warning" :closable="false" show-icon />
    </el-form>
    <template #footer>
      <el-button :disabled="submitting" @click="dialogVisible = false">取消</el-button>
      <el-button type="primary" :loading="submitting || recognizingContract" :disabled="recognizingContract" @click="createUser">
        {{ contractRecognitionPhase === 'preparing' ? '正在准备上传' : contractRecognitionPhase === 'uploading' ? '正在上传合同' : contractRecognitionPhase === 'confirming' ? '正在确认合同文件' : recognizingContract ? '正在识别合同' : '创建账号' }}
      </el-button>
    </template>
  </el-dialog>
  <el-dialog v-model="credentialsDialogVisible" title="员工账号创建成功" width="min(520px, 94vw)" :close-on-click-modal="false" :close-on-press-escape="false" :show-close="false" @closed="clearInitialCredentials"><p class="dialog-intro">请将以下信息转交员工。关闭后，初始密码无法再次查看。</p><div class="credential-row"><span>登录手机号</span><strong>{{ initialCredentials?.phone }}</strong></div><div class="credential-row"><span>初始密码</span><code>{{ initialCredentials?.password }}</code></div><template #footer><el-button type="primary" @click="credentialsDialogVisible = false">我已记录</el-button></template></el-dialog>
  <el-dialog v-model="detailVisible" :title="`${detail?.display_name || '员工'}资料`" width="min(620px, 94vw)"><div v-if="detail" class="detail-grid"><div><span>姓名</span><strong>{{ detail.display_name }}</strong></div><div><span>手机号</span><strong>{{ detail.username }}</strong></div><div><span>身份证号</span><strong>{{ detail.id_number_masked || '—' }}</strong></div><div><span>业务身份</span><strong>{{ roleLabel(detail.business_role) }}</strong></div><div><span>所属部门</span><strong>{{ detail.department_name || '—' }}</strong></div><div><span>所属团队</span><strong>{{ detail.team_name || '—' }}</strong></div><div><span>直属上级</span><strong>{{ detail.manager_name || '—' }}</strong></div><div><span>状态</span><el-tag :type="detail.is_active ? 'success' : 'info'">{{ detail.is_active ? '启用中' : '已停用' }}</el-tag></div></div><template #footer><el-button @click="detailVisible = false">关闭</el-button><el-button type="primary" @click="detailVisible = false; openEdit(detail)">调整身份与组织</el-button></template></el-dialog>
  <el-dialog v-model="editing" :title="`调整员工：${detail?.display_name || ''}`" width="min(560px, 94vw)"><el-form v-if="detail" label-position="top"><el-form-item label="业务身份"><el-select v-model="editForm.business_role" class="full-width"><el-option v-for="role in businessRoles" :key="role.value" :label="role.label" :value="role.value"/></el-select></el-form-item><el-form-item v-if="editForm.business_role !== 'founder'" label="所属部门"><el-select v-model="editForm.department_id" clearable placeholder="请选择启用中的部门" class="full-width"><el-option v-for="department in availableDepartments" :key="department.id" :label="department.name" :value="department.id"/><el-option v-if="editForm.department_id && !availableDepartments.some((item) => item.id === editForm.department_id)" :label="`${editDepartmentLabel(editForm.department_id)}（保留现有归属）`" :value="editForm.department_id" disabled/></el-select></el-form-item><el-form-item v-if="editNeedsTeam" label="所属团队"><el-select v-model="editForm.team_id" clearable placeholder="请选择启用中的团队" class="full-width"><el-option v-for="team in editTeams" :key="team.id" :label="team.name" :value="team.id"/><el-option v-if="editForm.team_id && !editTeams.some((item) => item.id === editForm.team_id)" :label="`${editTeamLabel(editForm.team_id)}（保留现有归属）`" :value="editForm.team_id" disabled/></el-select></el-form-item><el-form-item label="账号状态"><el-switch v-model="editForm.is_active" active-text="启用" inactive-text="停用"/></el-form-item><el-alert title="负责人变更通过身份及组织归属完成。姓名、手机号、身份证号和密码为只读资料。" type="info" :closable="false" show-icon/></el-form><template #footer><el-button @click="editing = false">取消</el-button><el-button type="primary" :loading="saving" @click="saveEdit">保存调整</el-button></template></el-dialog>
  <contract-local-preview v-model="contractPreviewVisible" :file="contractPreviewFile" />
</template>

<style scoped>
.user-action-buttons { display: flex; align-items: center; gap: 8px; overflow: visible; white-space: nowrap; }
.user-action-buttons :deep(.el-button + .el-button) { margin-left: 0; }
.users-table :deep(.user-action-column .cell) { overflow: visible; white-space: nowrap; }
.contract-entry { margin-left: 0; vertical-align: middle; overflow: visible; }
.contract-entry :deep(.el-badge__content.is-fixed.is-dot) {
  top: 3px;
  right: 3px;
  width: 8px;
  height: 8px;
  padding: 0;
  border: 1px solid var(--el-bg-color);
  border-radius: 50%;
  transform: translate(50%, -50%);
}
.date-inputs { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 0 12px; }
.date-inputs :deep(.el-date-editor) { width: 100%; }
.contract-form-hint { margin: 0 0 12px; color: var(--el-text-color-secondary); font-size: 13px; }
.contract-file-picker { display: grid; width: 100%; gap: 10px; min-width: 0; }
.contract-file-row, .contract-file-list li, .contract-file-actions { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
.contract-file-row span, .contract-file-list li > span:first-child { overflow-wrap: anywhere; }
.contract-file-picker input { max-width: 100%; }
.contract-file-list { display: grid; gap: 8px; list-style: none; margin: 0; padding: 0; }
</style>

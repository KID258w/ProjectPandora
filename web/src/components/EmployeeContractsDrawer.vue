<script setup>
import { computed, h, onBeforeUnmount, ref, watch } from 'vue'
import axios from 'axios'
import { ElMessage, ElMessageBox } from 'element-plus'
import EmployeeContractCard from './EmployeeContractCard.vue'
import ContractLocalPreview from './ContractLocalPreview.vue'
import { adminApi, getApiErrorMessage, unwrapResponse } from '../services/http'
import {
  CONTRACT_FILE_ACCEPT, MAX_SUPPLEMENT_FILES, changedContractFields, contractArchiveStatus, contractDraftErrors,
  contractFileError, contractFileSizeLabel, readContractArchive, requireContractFileUrl, saveContractDraft,
  supportsContractOcrFile, uploadContractFile,
} from '../services/employeeContracts'

const props = defineProps({ employee: { type: Object, required: true } })
const visible = defineModel({ type: Boolean, default: false })
const emit = defineEmits(['summary'])

const archive = ref(null)
const loading = ref(false)
const loadError = ref('')
const draft = ref(null)
const mainFileInput = ref(null)
const supplementsFileInput = ref(null)
const formErrors = ref({})
const selectionError = ref('')
const saveError = ref('')
const saving = ref(false)
const fileBusy = ref(false)
const recognitionMessage = ref('')
const recognizingContract = ref(false)
const fileFailure = ref(null)
const preview = ref(null)
const localPreviewFile = ref(null)
const localPreviewVisible = ref(false)
let archiveRequest = 0
let fileRequest = 0
let recognitionRequest = 0
let active = true
let editedDateVersions = { signed_date: 0, start_date: 0, end_date: 0 }

const status = computed(() => archive.value && contractArchiveStatus(archive.value))
const registerLabel = computed(() => {
  if (archive.value?.current) return '登记续签'
  return status.value?.label === '未签订' ? '登记合同' : '登记新合同'
})
const sections = computed(() => archive.value ? [
  { title: '当前合同', records: archive.value.current ? [archive.value.current] : [] },
  { title: '待生效续签', records: archive.value.pending },
  { title: '历史合同', records: archive.value.history },
] : [])
const dateFields = [
  { key: 'signed_date', label: '签订日期' },
  { key: 'start_date', label: '开始日期' },
  { key: 'end_date', label: '结束日期' },
]

async function loadArchive() {
  const request = ++archiveRequest
  loading.value = true
  loadError.value = ''
  try {
    const data = unwrapResponse(await adminApi.employeeContracts(props.employee.id))
    if (request !== archiveRequest) return
    archive.value = readContractArchive(data)
    emit('summary', props.employee.id, archive.value.expiringSoon)
  } catch (error) {
    if (request !== archiveRequest) return
    archive.value = null
    loadError.value = getApiErrorMessage(error)
  } finally {
    if (request === archiveRequest) loading.value = false
  }
}

watch(visible, (open) => {
  if (open) {
    loadArchive()
    return
  }
  archiveRequest += 1
  fileRequest += 1
  recognitionRequest += 1
  archive.value = null
  closePreview()
  fileFailure.value = null
  recognitionMessage.value = ''
  recognizingContract.value = false
  fileBusy.value = false
  draft.value = null
}, { immediate: true })

onBeforeUnmount(() => {
  active = false
  archiveRequest += 1
  fileRequest += 1
  recognitionRequest += 1
  closePreview()
})

function closePreview() {
  if (preview.value) URL.revokeObjectURL(preview.value.url)
  preview.value = null
}

function closeDrawer(done) {
  if (!saving.value) done()
}

function savedFile(file) {
  return { attachmentId: file.id, name: file.original_name, size_bytes: file.size_bytes }
}

function openEditor(title, contract) {
  formErrors.value = {}
  selectionError.value = ''
  saveError.value = ''
  fileFailure.value = null
  recognitionMessage.value = ''
  recognizingContract.value = false
  draft.value = {
    original: contract ?? null,
    title,
    signed_date: contract?.signed_date ?? '',
    start_date: contract?.start_date ?? '',
    end_date: contract?.end_date ?? '',
    main: contract ? savedFile(contract.main_attachment) : null,
    supplements: contract ? contract.supplement_attachments.map(savedFile) : [],
  }
  editedDateVersions = { signed_date: 0, start_date: 0, end_date: 0 }
}

function markDateEdited(field) {
  editedDateVersions[field] += 1
  delete formErrors.value[field]
}

function openLocalPreview(entry) {
  if (!entry?.file) return
  localPreviewFile.value = entry.file
  localPreviewVisible.value = true
}

function showIdentityMismatchWarning(mismatches) {
  const message = h('div', { class: 'company-item-action company-item-action--identity' }, [
    h('div', { class: 'company-item-action__heading' }, [
      h('span', { class: 'company-item-action__icon', 'aria-hidden': 'true' }, '!'),
      h('div', { class: 'company-item-action__heading-copy' }, [
        h('p', { class: 'company-item-action__eyebrow' }, '合同资料核对'),
        h('h2', { class: 'company-item-action__title' }, '员工信息不一致'),
      ]),
    ]),
    h('p', { class: 'company-item-action__description' }, '合同识别出的员工资料与当前档案不一致，请核对合同信息。'),
    h('div', { class: 'company-item-action__item' }, [
      h('span', '差异字段'),
      h('strong', mismatches.join('、')),
    ]),
    h('div', { class: 'company-item-action__note' }, [
      h('span', { 'aria-hidden': 'true' }, 'i'),
      h('p', '系统不会修改员工档案。确认后仍可继续保存合同。'),
    ]),
  ])

  return ElMessageBox.alert(message, '员工信息不一致', {
    customClass: 'company-item-action-dialog company-item-action-dialog--identity',
    modalClass: 'operation-feedback-mask',
    confirmButtonText: '我知道了',
    confirmButtonClass: 'company-item-action__confirm',
    showClose: false,
    closeOnClickModal: false,
    closeOnPressEscape: true,
    lockScroll: true,
    center: false,
  }).catch(() => undefined)
}

function uploadEntry(entry) {
  return uploadContractFile(entry, {
    createIntent: async (payload) => unwrapResponse(await adminApi.createAttachmentUploadIntent(payload)),
    putFile: (url, file, headers) => axios.put(url, file, {
      headers, timeout: 120000, withCredentials: false,
    }).catch(() => { throw new Error(`文件「${file.name}」上传失败，请重试。`) }),
    complete: (id) => adminApi.completeAttachmentUpload(id),
  })
}

async function recognizeMainFile(entry) {
  const request = ++recognitionRequest
  const versions = { ...editedDateVersions }
  if (!supportsContractOcrFile(entry.file)) {
    recognizingContract.value = false
    recognitionMessage.value = '此文件格式不支持自动识别，请手动填写合同日期。'
    return
  }
  recognizingContract.value = true
  recognitionMessage.value = '正在发送主合同到后端识别，请核对自动填写的日期。'
  try {
    const response = unwrapResponse(await adminApi.recognizeEmployeeContract(entry.file, props.employee.id))
    // Vue proxies entries stored in reactive state; the request counter is the reliable stale-response check.
    if (request !== recognitionRequest || !visible.value) return
    const fields = response?.recognized_fields || {}
    for (const field of Object.keys(editedDateVersions)) {
      if (editedDateVersions[field] === versions[field] && fields[field]) {
        draft.value[field] = fields[field]
        delete formErrors.value[field]
      }
    }
    recognitionMessage.value = '识别完成，请核对合同日期；未识别出的字段请手动填写。'
    const labels = { display_name: '姓名', id_number: '身份证号', username: '手机号' }
    const mismatches = (response?.identity_mismatch_fields || []).map((field) => labels[field]).filter(Boolean)
    if (mismatches.length) {
      void showIdentityMismatchWarning(mismatches)
    }
  } catch (error) {
    if (request === recognitionRequest && visible.value) {
      recognitionMessage.value = `${getApiErrorMessage(error)} 可手动填写日期后继续。`
    }
  } finally {
    if (request === recognitionRequest) recognizingContract.value = false
  }
}

function selectFiles(event, isMain) {
  const files = Array.from(event.target.files)
  event.target.value = ''
  if (!files.length || !draft.value) return
  selectionError.value = ''
  if (!isMain && draft.value.supplements.length + files.length > MAX_SUPPLEMENT_FILES) {
    selectionError.value = '补充材料最多添加 9 份。'
    return
  }
  for (const file of files) {
    const reason = contractFileError(file)
    if (reason) {
      selectionError.value = `${file.name}：${reason}`
      return
    }
  }
  const entries = files.map((file) => ({ file, name: file.name, attachmentId: null }))
  if (isMain) {
    draft.value.main = entries[0]
    delete formErrors.value.main
    recognitionMessage.value = ''
    recognizeMainFile(entries[0])
  } else {
    draft.value.supplements.push(...entries)
  }
}

async function save() {
  if (!draft.value || saving.value || recognizingContract.value) return
  formErrors.value = contractDraftErrors(draft.value)
  saveError.value = ''
  if (Object.keys(formErrors.value).length) return

  const userId = props.employee.id
  const original = draft.value.original
  recognitionRequest += 1
  recognitionMessage.value = ''
  const persist = async (payload) => {
    if (!original) {
      await adminApi.createEmployeeContract(userId, payload)
      return true
    }
    const changes = changedContractFields(original, payload)
    if (!Object.keys(changes).length) return false
    await adminApi.updateEmployeeContract(userId, original.id, changes)
    return true
  }

  saving.value = true
  try {
    const changed = await saveContractDraft(draft.value, uploadEntry, persist)
    if (!active) return
    draft.value = null
    if (changed) {
      ElMessage.success('合同已归档')
      await loadArchive()
    }
  } catch (error) {
    saveError.value = getApiErrorMessage(error)
  } finally {
    saving.value = false
  }
}

function cancelEdit() {
  recognitionRequest += 1
  recognizingContract.value = false
  recognitionMessage.value = ''
  draft.value = null
}

async function openFile(contractId, file, action) {
  if (fileBusy.value) return
  const request = ++fileRequest
  fileBusy.value = true
  fileFailure.value = null
  try {
    const response = action === 'preview'
      ? await adminApi.employeeContractFilePreview(props.employee.id, contractId, file.id)
      : await adminApi.employeeContractFileDownload(props.employee.id, contractId, file.id)
    if (request !== fileRequest) return
    const url = requireContractFileUrl(unwrapResponse(response)?.url)
    const object = await fetch(url, {
      cache: 'no-store', credentials: 'omit', referrerPolicy: 'no-referrer', signal: AbortSignal.timeout(45000),
    }).catch(() => { throw new Error('文件暂时无法读取，请重试。') })
    if (!object.ok) throw new Error('文件暂时无法读取，请重试。')
    const blob = await object.blob()
    if (request !== fileRequest) return
    if (action === 'preview') {
      const previewBlob = new Blob([blob], { type: file.mime_type })
      preview.value = { url: URL.createObjectURL(previewBlob), file, contractId }
    } else {
      const objectUrl = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = objectUrl
      link.download = file.original_name
      document.body.append(link)
      link.click()
      link.remove()
      // Give the browser time to begin the download before revoking its URL.
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000)
    }
  } catch (error) {
    if (request === fileRequest) fileFailure.value = { contractId, file, action, message: getApiErrorMessage(error) }
  } finally {
    if (request === fileRequest) fileBusy.value = false
  }
}

function previewFailed() {
  if (!preview.value) return
  const { contractId, file } = preview.value
  closePreview()
  fileFailure.value = { contractId, file, action: 'preview', message: '文件预览未能加载，请重试。' }
}
</script>

<template>
  <el-drawer v-model="visible" direction="rtl" :size="'min(680px, 100vw)'" :title="`${employee.display_name} · 合同档案`"
             :before-close="closeDrawer" :show-close="!saving" :close-on-press-escape="!saving"
             :close-on-click-modal="false">
    <div v-if="loading" class="archive-message" role="status">正在读取合同档案…</div>
    <div v-else-if="loadError" class="archive-message" role="alert">
      <el-alert :title="loadError" type="error" :closable="false" show-icon />
      <el-button @click="loadArchive">重新加载</el-button>
    </div>
    <div v-else-if="archive" class="contract-archive">
      <div class="archive-toolbar">
        <el-tag :type="status.type">{{ status.label }}</el-tag>
        <el-button v-if="!draft && !preview" type="primary" :disabled="fileBusy"
                   @click="openEditor(registerLabel)">
          {{ registerLabel }}
        </el-button>
      </div>

      <template v-if="draft">
        <h2>{{ draft.title }}</h2>
        <el-form label-position="top" :disabled="saving" @submit.prevent="save">
          <div class="date-inputs">
            <el-form-item v-for="field in dateFields" :key="field.key" :label="field.label"
                          :error="formErrors[field.key]" required>
              <el-date-picker v-model="draft[field.key]" type="date" value-format="YYYY-MM-DD"
                              :placeholder="field.label" @change="markDateEdited(field.key)" />
            </el-form-item>
          </div>
          <el-form-item label="主合同文件" required :error="formErrors.main">
            <div class="file-picker">
              <div class="file-row">
                <span v-if="draft.main">{{ draft.main.name }} <small>{{ contractFileSizeLabel(draft.main) }}</small></span>
                <el-button v-if="draft.main?.file" link type="primary" @click="openLocalPreview(draft.main)">预览</el-button>
              </div>
              <el-button :disabled="saving" @click="mainFileInput?.click()">选择文件</el-button>
              <input ref="mainFileInput" type="file" hidden aria-label="选择主合同文件"
                     :accept="CONTRACT_FILE_ACCEPT" :disabled="saving" @change="selectFiles($event, true)" />
            </div>
          </el-form-item>
          <el-form-item :label="`补充材料（${draft.supplements.length}/9）`">
            <div class="file-picker">
              <ul v-if="draft.supplements.length" class="selected-files">
                <li v-for="(entry, index) in draft.supplements" :key="index">
                  <span>{{ entry.name }} <small>{{ contractFileSizeLabel(entry) }}</small></span>
                  <span class="file-actions">
                    <el-button v-if="entry.file" link type="primary" @click="openLocalPreview(entry)">预览</el-button>
                    <el-button link type="danger" @click="draft.supplements.splice(index, 1)">移除</el-button>
                  </span>
                </li>
              </ul>
              <el-button :disabled="saving || draft.supplements.length >= MAX_SUPPLEMENT_FILES"
                         @click="supplementsFileInput?.click()">选择文件</el-button>
              <input ref="supplementsFileInput" type="file" multiple hidden aria-label="选择补充材料"
                     :accept="CONTRACT_FILE_ACCEPT" :disabled="saving || draft.supplements.length >= MAX_SUPPLEMENT_FILES"
                     @change="selectFiles($event, false)" />
            </div>
          </el-form-item>
          <p class="file-constraints">单文件最多 10 MiB。支持 PDF、PNG、JPEG、TXT、DOC、DOCX、XLS、XLSX。</p>
          <p v-if="recognitionMessage" class="recognition-message" role="status">{{ recognitionMessage }}</p>
          <el-alert v-if="selectionError" :title="selectionError" type="warning" show-icon :closable="false" />
          <el-alert v-if="saveError" :title="saveError" type="error" show-icon :closable="false" />
          <p v-if="saving" role="status">正在验证文件并归档…</p>
          <div class="form-actions">
            <el-button :disabled="saving" @click="cancelEdit">取消</el-button>
            <el-button type="primary" native-type="submit" :loading="saving || recognizingContract"
                       :disabled="recognizingContract">
              {{ recognizingContract ? '正在识别合同' : saveError ? '重试保存' : '保存合同' }}
            </el-button>
          </div>
        </el-form>
      </template>

      <template v-else-if="preview">
        <div class="archive-toolbar">
          <h2>{{ preview.file.original_name }}</h2>
          <el-button @click="closePreview">返回合同档案</el-button>
        </div>
        <img v-if="preview.file.mime_type.startsWith('image/')" class="preview-image" :src="preview.url"
             :alt="preview.file.original_name" referrerpolicy="no-referrer" @error="previewFailed" />
        <iframe v-else class="preview-pdf" :src="preview.url" :title="preview.file.original_name"
                referrerpolicy="no-referrer" @error="previewFailed" />
      </template>

      <template v-else>
        <div v-if="fileFailure" class="archive-message" role="alert">
          <el-alert :title="fileFailure.message" type="error" :closable="false" show-icon />
          <el-button @click="openFile(fileFailure.contractId, fileFailure.file, fileFailure.action)">
            {{ fileFailure.action === 'preview' ? '重试预览' : '重试下载' }}
          </el-button>
        </div>
        <el-empty v-if="status.label === '未签订'" description="系统中暂无该员工的合同档案" />
        <template v-for="section in sections" :key="section.title">
          <section v-if="section.records.length" class="contract-section">
            <h2>{{ section.title }}</h2>
            <employee-contract-card v-for="contract in section.records" :key="contract.id"
                                    :contract="contract" :file-busy="fileBusy"
                                    @edit="openEditor('编辑合同', $event)" @file-action="openFile" />
          </section>
        </template>
      </template>
    </div>
  </el-drawer>
  <contract-local-preview v-model="localPreviewVisible" :file="localPreviewFile" />
</template>

<style scoped>
.contract-archive, .contract-section, .archive-message, .file-picker { display: grid; gap: 10px; }
.contract-archive { gap: 18px; }
.contract-archive h2 { margin: 0; color: var(--el-text-color-primary); font-size: 16px; overflow-wrap: anywhere; }
.archive-toolbar, .selected-files li, .file-row, .file-actions { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.archive-toolbar .el-button { flex-shrink: 0; }
.archive-message { justify-items: start; }
.date-inputs { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 0 12px; }
.date-inputs :deep(.el-date-editor) { width: 100%; }
.file-picker { width: 100%; min-width: 0; overflow-wrap: anywhere; }
.selected-files { list-style: none; padding: 0; margin: 0; }
.file-constraints { margin: 0 0 12px; color: var(--el-text-color-secondary); font-size: 12px; }
.recognition-message { margin: 0; color: var(--el-text-color-secondary); font-size: 13px; }
.form-actions { display: flex; justify-content: end; margin-top: 16px; }
.preview-image { max-width: 100%; max-height: 70vh; object-fit: contain; justify-self: center; }
.preview-pdf { width: 100%; height: 70vh; border: 1px solid var(--el-border-color); border-radius: 6px; }
</style>

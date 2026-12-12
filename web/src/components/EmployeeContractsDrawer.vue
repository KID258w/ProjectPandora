<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import axios from 'axios'
import { ElMessage } from 'element-plus'
import EmployeeContractCard from './EmployeeContractCard.vue'
import { adminApi, getApiErrorMessage, unwrapResponse } from '../services/http'
import {
  CONTRACT_FILE_ACCEPT, MAX_SUPPLEMENT_FILES, changedContractFields, contractArchiveStatus, contractDraftErrors,
  contractFileError, readContractArchive, requireContractFileUrl, saveContractDraft, uploadContractFile,
} from '../services/employeeContracts'

const props = defineProps({ employee: { type: Object, required: true } })
const visible = defineModel({ type: Boolean, default: false })
const emit = defineEmits(['summary'])

const archive = ref(null)
const loading = ref(false)
const loadError = ref('')
const draft = ref(null)
const formErrors = ref({})
const selectionError = ref('')
const saveError = ref('')
const saving = ref(false)
const fileBusy = ref(false)
const fileFailure = ref(null)
const preview = ref(null)
let archiveRequest = 0
let fileRequest = 0
let active = true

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
  archive.value = null
  closePreview()
  fileFailure.value = null
  fileBusy.value = false
  draft.value = null
}, { immediate: true })

onBeforeUnmount(() => {
  active = false
  archiveRequest += 1
  fileRequest += 1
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
  return { attachmentId: file.id, name: file.original_name }
}

function openEditor(title, contract) {
  formErrors.value = {}
  selectionError.value = ''
  saveError.value = ''
  fileFailure.value = null
  draft.value = {
    original: contract ?? null,
    title,
    signed_date: contract?.signed_date ?? '',
    start_date: contract?.start_date ?? '',
    end_date: contract?.end_date ?? '',
    main: contract ? savedFile(contract.main_attachment) : null,
    supplements: contract ? contract.supplement_attachments.map(savedFile) : [],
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
  } else {
    draft.value.supplements.push(...entries)
  }
}

async function save() {
  if (!draft.value || saving.value) return
  formErrors.value = contractDraftErrors(draft.value)
  saveError.value = ''
  if (Object.keys(formErrors.value).length) return

  const userId = props.employee.id
  const original = draft.value.original
  const upload = (entry) => uploadContractFile(entry, {
    createIntent: async (payload) => unwrapResponse(await adminApi.createAttachmentUploadIntent(payload)),
    putFile: (url, file, headers) => axios.put(url, file, {
      headers, timeout: 120000, withCredentials: false,
    }).catch(() => { throw new Error(`文件「${file.name}」上传失败，请重试。`) }),
    complete: (id) => adminApi.completeAttachmentUpload(id),
  })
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
    const changed = await saveContractDraft(draft.value, upload, persist)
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
                              :placeholder="field.label" @change="delete formErrors[field.key]" />
            </el-form-item>
          </div>
          <el-form-item label="主合同文件" required :error="formErrors.main">
            <div class="file-picker">
              <span v-if="draft.main">{{ draft.main.name }}</span>
              <input type="file" aria-label="主合同文件" :accept="CONTRACT_FILE_ACCEPT" :disabled="saving"
                     @change="selectFiles($event, true)" />
            </div>
          </el-form-item>
          <el-form-item :label="`补充材料（${draft.supplements.length}/9）`">
            <div class="file-picker">
              <ul v-if="draft.supplements.length" class="selected-files">
                <li v-for="(entry, index) in draft.supplements" :key="index">
                  <span>{{ entry.name }}</span>
                  <el-button link type="danger" @click="draft.supplements.splice(index, 1)">移除</el-button>
                </li>
              </ul>
              <input type="file" multiple aria-label="补充材料" :accept="CONTRACT_FILE_ACCEPT"
                     :disabled="saving || draft.supplements.length >= MAX_SUPPLEMENT_FILES"
                     @change="selectFiles($event, false)" />
            </div>
          </el-form-item>
          <p class="file-constraints">单文件最多 10 MiB。支持 PDF、PNG、JPEG、TXT、DOC、DOCX、XLS、XLSX。</p>
          <el-alert v-if="selectionError" :title="selectionError" type="warning" show-icon :closable="false" />
          <el-alert v-if="saveError" :title="saveError" type="error" show-icon :closable="false" />
          <p v-if="saving" role="status">正在验证文件并归档…</p>
          <div class="form-actions">
            <el-button :disabled="saving" @click="draft = null">取消</el-button>
            <el-button type="primary" native-type="submit" :loading="saving">
              {{ saveError ? '重试保存' : '保存合同' }}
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
</template>

<style scoped>
.contract-archive, .contract-section, .archive-message, .file-picker { display: grid; gap: 10px; }
.contract-archive { gap: 18px; }
.contract-archive h2 { margin: 0; color: var(--el-text-color-primary); font-size: 16px; overflow-wrap: anywhere; }
.archive-toolbar, .selected-files li { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.archive-toolbar .el-button { flex-shrink: 0; }
.archive-message { justify-items: start; }
.date-inputs { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 0 12px; }
.date-inputs :deep(.el-date-editor) { width: 100%; }
.file-picker { width: 100%; min-width: 0; overflow-wrap: anywhere; }
.file-picker input { max-width: 100%; }
.selected-files { list-style: none; padding: 0; margin: 0; }
.file-constraints { margin: 0 0 12px; color: var(--el-text-color-secondary); font-size: 12px; }
.form-actions { display: flex; justify-content: end; margin-top: 16px; }
.preview-image { max-width: 100%; max-height: 70vh; object-fit: contain; justify-self: center; }
.preview-pdf { width: 100%; height: 70vh; border: 1px solid var(--el-border-color); border-radius: 6px; }
</style>

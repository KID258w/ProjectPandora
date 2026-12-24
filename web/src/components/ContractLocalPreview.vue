<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { canPreviewContractFile, contractFileMime } from '../services/employeeContracts'

const props = defineProps({ file: { type: Object, default: null } })
const visible = defineModel({ type: Boolean, default: false })
const objectUrl = ref('')
const mimeType = computed(() => props.file ? contractFileMime(props.file) : '')
const canPreview = computed(() => props.file && canPreviewContractFile(props.file))

function releaseUrl() {
  if (objectUrl.value) URL.revokeObjectURL(objectUrl.value)
  objectUrl.value = ''
}

watch([visible, () => props.file], ([open, file]) => {
  releaseUrl()
  if (open && file && canPreview.value) objectUrl.value = URL.createObjectURL(file)
})
watch(objectUrl, (url) => {
  if (url && !canPreview.value) visible.value = false
})
onBeforeUnmount(releaseUrl)
</script>

<template>
  <el-dialog v-model="visible" :title="file?.name || '文件预览'" width="min(900px, 96vw)" destroy-on-close>
    <img v-if="canPreview && mimeType.startsWith('image/')" class="local-image" :src="objectUrl"
         :alt="file.name" referrerpolicy="no-referrer" />
    <iframe v-else-if="canPreview && mimeType === 'application/pdf'" class="local-pdf" :src="objectUrl"
            :title="file.name" referrerpolicy="no-referrer" />
    <div v-else class="unsupported-preview">
      <p>该格式不能在浏览器中预览。</p>
      <strong>{{ file?.name }}</strong>
      <span v-if="file">{{ (file.size / 1024 / 1024).toFixed(2) }} MiB</span>
    </div>
  </el-dialog>
</template>

<style scoped>
.local-image { display: block; max-width: 100%; max-height: 72vh; object-fit: contain; margin: auto; }
.local-pdf { width: 100%; height: 72vh; border: 1px solid var(--el-border-color); border-radius: 6px; }
.unsupported-preview { display: grid; gap: 10px; justify-items: center; padding: 30px; color: var(--el-text-color-secondary); }
.unsupported-preview strong { color: var(--el-text-color-primary); overflow-wrap: anywhere; }
</style>

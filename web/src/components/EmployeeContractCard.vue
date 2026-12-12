<script setup>
import { canPreviewContractFile } from '../services/employeeContracts'

defineProps({
  contract: { type: Object, required: true },
  fileBusy: { type: Boolean, default: false },
})
defineEmits(['edit', 'file-action'])
</script>

<template>
  <article class="contract-card">
    <div class="contract-card-heading">
      <dl class="contract-dates">
        <div><dt>签订日期</dt><dd>{{ contract.signed_date }}</dd></div>
        <div><dt>开始日期</dt><dd>{{ contract.start_date }}</dd></div>
        <div><dt>结束日期</dt><dd>{{ contract.end_date }}</dd></div>
      </dl>
      <el-button link type="primary" :disabled="fileBusy" @click="$emit('edit', contract)">编辑</el-button>
    </div>
    <ul class="contract-files">
      <li v-for="(file, index) in [contract.main_attachment, ...contract.supplement_attachments]"
          :key="file.id">
        <div class="contract-file-name">
          <small>{{ index === 0 ? '主合同' : '补充材料' }}</small>
          <span>{{ file.original_name }}</span>
        </div>
        <el-button v-if="canPreviewContractFile(file)" link type="primary" :disabled="fileBusy"
                   @click="$emit('file-action', contract.id, file, 'preview')">预览</el-button>
        <el-button link type="primary" :disabled="fileBusy"
                   @click="$emit('file-action', contract.id, file, 'download')">下载</el-button>
      </li>
    </ul>
  </article>
</template>

<style scoped>
.contract-card { padding: 14px; border: 1px solid var(--el-border-color); border-radius: 8px; }
.contract-card-heading { display: flex; justify-content: space-between; gap: 12px; align-items: flex-start; }
.contract-dates { display: flex; flex-wrap: wrap; margin: 0; gap: 12px 22px; }
.contract-dates dt, .contract-file-name small { font-size: 12px; color: var(--el-text-color-secondary); }
.contract-dates dd { margin: 4px 0 0; }
.contract-files { list-style: none; padding: 0; margin: 10px 0 0; }
.contract-files li { display: flex; align-items: center; gap: 12px; padding: 7px 0; border-top: 1px solid var(--el-border-color-lighter); }
.contract-file-name { flex: 1; min-width: 0; display: grid; gap: 2px; overflow-wrap: anywhere; }
.contract-files :deep(.el-button) { margin: 0; }
</style>

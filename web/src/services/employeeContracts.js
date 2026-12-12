export const MAX_SUPPLEMENT_FILES = 9
export const MAX_CONTRACT_FILE_BYTES = 10 * 1024 * 1024
const mimeByExtension = {
  pdf: 'application/pdf',
  png: 'image/png',
  jpg: 'image/jpeg',
  jpeg: 'image/jpeg',
  txt: 'text/plain',
  doc: 'application/msword',
  docx: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
  xls: 'application/vnd.ms-excel',
  xlsx: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
}
export const CONTRACT_FILE_ACCEPT = Object.keys(mimeByExtension).map((extension) => `.${extension}`).join(',')

export function contractFileMime(file) {
  const dot = file.name.lastIndexOf('.')
  const extension = dot < 0 ? '' : file.name.slice(dot + 1).toLowerCase()
  return Object.hasOwn(mimeByExtension, extension) ? mimeByExtension[extension] : null
}

export function contractFileError(file) {
  if (!contractFileMime(file)) return '仅支持 PDF、PNG、JPEG、TXT、DOC、DOCX、XLS、XLSX 文件。'
  if (file.size <= 0) return '文件不能为空。'
  if (file.size > MAX_CONTRACT_FILE_BYTES) return '单个文件不能超过 10 MiB。'
  return ''
}

export function canPreviewContractFile(file) {
  return ['application/pdf', 'image/png', 'image/jpeg'].includes(file.mime_type)
}

export function readContractArchive(data) {
  if (!data || !Object.hasOwn(data, 'current_contract') || typeof data.expiring_soon !== 'boolean' ||
      !Array.isArray(data.pending_contracts) || !Array.isArray(data.history)) {
    throw new Error('合同档案响应缺少数据，请重试。')
  }
  return {
    current: data.current_contract,
    pending: data.pending_contracts,
    history: [...data.history].sort((a, b) => b.signed_date.localeCompare(a.signed_date) || b.id - a.id),
    expiringSoon: data.expiring_soon,
  }
}

export function contractArchiveStatus(archive) {
  if (archive.current) return { label: '有合同', type: 'success' }
  if (archive.pending.length || archive.history.length) return { label: '已失效', type: 'warning' }
  return { label: '未签订', type: 'info' }
}

export function contractDraftErrors(draft) {
  const errors = {}
  for (const [field, label] of [['signed_date', '签订日期'], ['start_date', '开始日期'], ['end_date', '结束日期']]) {
    const value = draft[field]
    if (!value) {
      errors[field] = `请选择${label}。`
    } else {
      const date = new Date(`${value}T00:00:00Z`)
      if (!/^\d{4}-\d{2}-\d{2}$/.test(value) || value.startsWith('0000-') ||
          Number.isNaN(date.getTime()) || date.toISOString().slice(0, 10) !== value) {
        errors[field] = `${label}无效。`
      }
    }
  }
  if (!errors.start_date && !errors.end_date && draft.start_date > draft.end_date) {
    errors.end_date = '结束日期不能早于开始日期。'
  }
  if (!draft.main) errors.main = '请选择主合同文件。'
  return errors
}

export function requireContractFileUrl(value) {
  if (typeof value !== 'string' || !value.startsWith('https://')) {
    throw new Error('没有获得有效的文件授权地址。')
  }
  const url = new URL(value)
  if (!url.hostname || url.username || url.password) {
    throw new Error('没有获得有效的文件授权地址。')
  }
  return value
}

// A file entry has an existing attachment id, or a local file awaiting verification.
export async function uploadContractFile(entry, { createIntent, putFile, complete }) {
  if (entry.attachmentId != null) return entry.attachmentId
  const { file } = entry
  const intent = await createIntent({
    purpose: 'employee_contract',
    original_name: file.name,
    mime_type: contractFileMime(file),
    size_bytes: file.size,
  })
  if (!Number.isInteger(intent?.attachment_id) || intent.attachment_id < 1) {
    throw new Error('没有获得有效的文件上传授权。')
  }
  await putFile(requireContractFileUrl(intent.upload_url), file, intent.headers)
  await complete(intent.attachment_id)
  entry.attachmentId = intent.attachment_id
  return entry.attachmentId
}

export async function saveContractDraft(draft, upload, persist) {
  const mainId = await upload(draft.main)
  const supplementIds = []
  for (const entry of draft.supplements) supplementIds.push(await upload(entry))
  return persist({
    signed_date: draft.signed_date,
    start_date: draft.start_date,
    end_date: draft.end_date,
    main_attachment_id: mainId,
    supplement_attachment_ids: supplementIds,
  })
}

export function changedContractFields(contract, payload) {
  const previous = {
    signed_date: contract.signed_date,
    start_date: contract.start_date,
    end_date: contract.end_date,
    main_attachment_id: contract.main_attachment.id,
    supplement_attachment_ids: contract.supplement_attachments.map((file) => file.id),
  }
  return Object.fromEntries(Object.entries(payload).filter(([key, value]) => {
    const before = previous[key]
    if (!Array.isArray(value)) return before !== value
    return before.length !== value.length || value.some((id, index) => id !== before[index])
  }))
}

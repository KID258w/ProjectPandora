import assert from 'node:assert/strict'
import test from 'node:test'
import {
  canPreviewContractFile, changedContractFields, contractArchiveStatus, contractDraftErrors, contractFileError,
  MAX_CONTRACT_FILE_BYTES, readContractArchive, requireContractFileUrl, saveContractDraft, uploadContractFile,
} from './employeeContracts.js'

const file = { name: '劳动合同.PDF', size: MAX_CONTRACT_FILE_BYTES }
const dates = { signed_date: '2026-12-11', start_date: '2027-01-01', end_date: '2027-12-31' }
const localFile = () => ({ file, attachmentId: null })

test('编辑只发送变更字段，移除所有补充文件时发送空数组', () => {
  const original = { ...dates, main_attachment: { id: 1 }, supplement_attachments: [{ id: 2 }] }
  const payload = { ...dates, main_attachment_id: 1, supplement_attachment_ids: [2] }
  assert.deepEqual(changedContractFields(original, payload), {})
  assert.deepEqual(changedContractFields(original, { ...payload, supplement_attachment_ids: [] }), {
    supplement_attachment_ids: [],
  })
})

test('档案区分四种状态，按签订日期倒序展示历史，使用服务端的提醒', () => {
  const empty = { current_contract: null, pending_contracts: [], history: [], expiring_soon: false }
  assert.equal(contractArchiveStatus(readContractArchive(empty)).label, '未签订')
  const archive = readContractArchive({
    ...empty,
    pending_contracts: [{ id: 4 }],
    history: [{ id: 1, signed_date: '2020-01-01' }, { id: 2, signed_date: '2024-01-01' }],
  })
  assert.equal(contractArchiveStatus(archive).label, '待生效')
  assert.deepEqual(archive.pending, [{ id: 4 }])
  assert.deepEqual(archive.history.map(({ id }) => id), [2, 1])
  assert.equal(contractArchiveStatus(readContractArchive({
    ...empty, history: [{ id: 1, signed_date: '2020-01-01' }],
  })).label, '已失效')
  assert.equal(contractArchiveStatus(readContractArchive({
    ...empty, current_contract: { id: 4 }, expiring_soon: true,
  })).label, '有合同')
  assert.equal(archive.expiringSoon, false)
  assert.throws(() => readContractArchive(null), /缺少数据/)
})

test('主合同和日期必填，允许同日生效和结束，拒绝倒置和无效日期', () => {
  assert.deepEqual(Object.keys(contractDraftErrors({})), ['signed_date', 'start_date', 'end_date', 'main'])
  assert.deepEqual(contractDraftErrors({ ...dates, end_date: dates.start_date, main: localFile() }), {})
  assert.match(contractDraftErrors({ ...dates, end_date: '2026-12-31', main: localFile() }).end_date, /早于/)
  assert.match(contractDraftErrors({ ...dates, signed_date: '2026-02-29', main: localFile() }).signed_date, /无效/)
})

test('文件白名单、大小边界和预览限制与接口一致', () => {
  for (const extension of ['pdf', 'png', 'jpg', 'jpeg', 'txt', 'doc', 'docx', 'xls', 'xlsx']) {
    assert.equal(contractFileError({ name: `合同.${extension}`, size: 1 }), '')
  }
  assert.equal(contractFileError(file), '')
  assert.match(contractFileError({ ...file, size: MAX_CONTRACT_FILE_BYTES + 1 }), /10 MiB/)
  assert.match(contractFileError({ ...file, size: 0 }), /不能为空/)
  assert.match(contractFileError({ name: 'pdf', size: 1 }), /仅支持/)
  assert.match(contractFileError({ name: '合同.zip', size: 1 }), /仅支持/)
  for (const mime_type of ['application/pdf', 'image/png', 'image/jpeg']) {
    assert.equal(canPreviewContractFile({ mime_type }), true)
  }
  assert.equal(canPreviewContractFile({ mime_type: 'text/plain' }), false)
  assert.throws(() => requireContractFileUrl('javascript:void(0)'), /授权地址/)
})

test('校验失败时不会提交替换，重试复用同一表单中已验证的文件', async () => {
  const first = localFile()
  const second = localFile()
  const draft = { ...dates, main: first, supplements: [{ attachmentId: 5 }, second] }
  let nextId = 10
  let saved
  const calls = []
  const storage = {
    createIntent(data) {
      assert.equal(data.purpose, 'employee_contract')
      return { attachment_id: nextId++, upload_url: 'https://cos.example.test/signed' }
    },
    putFile() { calls.push('put') },
    complete(id) {
      calls.push(id)
      if (id === 11) throw new Error('COS 校验失败')
    },
  }
  const upload = (entry) => uploadContractFile(entry, storage)
  const persist = (payload) => { saved = payload }
  await assert.rejects(saveContractDraft(draft, upload, persist), /COS 校验失败/)
  assert.equal(saved, undefined)
  assert.equal(first.attachmentId, 10)
  assert.equal(second.attachmentId, null)
  await saveContractDraft(draft, upload, persist)
  assert.deepEqual(calls, ['put', 10, 'put', 11, 'put', 12])
  assert.deepEqual(saved, { ...dates, main_attachment_id: 10, supplement_attachment_ids: [5, 12] })
})

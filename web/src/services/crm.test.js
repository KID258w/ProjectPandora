import assert from 'node:assert/strict'
import test from 'node:test'
import {
  buildCustomerQuery,
  buildOrderQuery,
  formatCrmDate,
  formatCrmMoney,
  getMembershipLabel,
  getOrderFilterError,
  importCounts,
  isSupportedImportFile,
} from './crm.js'

test('customer query trims search and sends both agreed filters with pagination', () => {
  assert.deepEqual(buildCustomerQuery({ keyword: '  林  ', membership: 'member', real_name: 'verified' }, 2, 20), {
    page: 2, page_size: 20, membership: 'member', real_name: 'verified', keyword: '林',
  })
  assert.equal(buildCustomerQuery({}).membership, 'all')
})

test('order query includes only nonempty filters and preserves inclusive date boundaries', () => {
  assert.deepEqual(buildOrderQuery({
    keyword: '  123 ', order_status: 'normal', payment_status: '', amount_min: '0', amount_max: '500.00',
    ordered_from: '2026-12-01', ordered_to: '2026-12-31',
  }, 3, 10), {
    page: 3, page_size: 10, keyword: '123', order_status: 'normal', amount_min: '0', amount_max: '500.00',
    ordered_from: '2026-12-01', ordered_to: '2026-12-31',
  })
})

test('order filter validation catches negative and inverted ranges', () => {
  assert.match(getOrderFilterError({ amount_min: '-1', amount_max: '' }), /非负/)
  assert.match(getOrderFilterError({ amount_min: '51', amount_max: '50' }), /不能高于/)
  assert.match(getOrderFilterError({ ordered_from: '2026-12-20', ordered_to: '2026-12-19' }), /不能晚于/)
  assert.equal(getOrderFilterError({ amount_min: '0', amount_max: '0', ordered_from: '2026-12-20', ordered_to: '2026-12-20' }), '')
})

test('CRM display helpers format membership, Shanghai dates and money', () => {
  assert.equal(getMembershipLabel('expired'), '已过期会员')
  assert.equal(formatCrmDate('2026-12-18T16:30:00Z'), '2026/12/19 00:30')
  assert.equal(formatCrmDate('2026-12-19', { dateOnly: true }), '2026/12/19')
  assert.equal(formatCrmMoney('1200'), '¥1,200.00')
  assert.equal(formatCrmMoney(null), '—')
})

test('Excel import accepts nonempty xlsx workbooks and summarizes row errors', () => {
  assert.equal(isSupportedImportFile({ name: 'mall.xlsx', size: 1 }), true)
  assert.equal(isSupportedImportFile({ name: 'mall.xls', size: 12 }), false)
  assert.equal(isSupportedImportFile({ name: 'empty.xlsx', size: 0 }), false)
  assert.deepEqual(importCounts({ total_rows: 4, created_orders: 1, row_errors: [{ row: 3 }, { row: 4 }] }).map(({ value }) => value), [4, 0, 0, 1, 0, 0, 2])
})

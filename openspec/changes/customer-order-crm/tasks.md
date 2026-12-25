# Tasks

Issue: [#73](https://github.com/KID258w/ProjectPandora/issues/73).

## 1. Backend CRM data and services

- [x] 1.1 Add CRM customer, online order, offline business, and customer-link models and migrations with unique order number, unique mall username, non-negative amount checks, foreign-key behavior, and query indexes. A local merge migration now resolves the two `accounts.0015` leaves.
- [x] 1.2 Implement Excel header validation, row parsing, account matching/customer creation, order upsert, member-profile update, duplicate-row handling, and row-level result reporting. Local fixes add field-level blank preservation and bounded workbook parsing.
- [x] 1.3 Implement customer and online-order serializers/services, server-side list search and filters, CRUD, and deletion behavior.
- [x] 1.4 Implement offline business creation/edit/delete and customer-specific relation edit/removal with transactional eligibility checks and orphan cleanup.
- [x] 1.5 Add Web endpoints using existing administrator auth/permissions and App read/write endpoints with founder-only mutation enforcement.
- [x] 1.6 Add backend verification for import successes/errors, unique order conflicts, membership eligibility, relationship scope, physical deletion, and App role authorization. Backend PRs reported CRM-specific and full-suite coverage; the local follow-up fixes have not been rerun.

## 2. Web administration console

- [x] 2.1 Add the customer navigation group and customer information list with name/username/phone search, membership and real-name filters, and verified-customer-first ordering.
- [x] 2.2 Implement customer details with imported mall profile information and a searchable/filterable online order list.
- [x] 2.3 Implement Excel import feedback including processed counts and source-row validation errors.
- [x] 2.4 Implement customer and online-order edit/delete flows with clear cascade warnings, following existing Web administrator permissions and presentation patterns.
  - Web evidence: `docs/test/msy-issue73-web-report.md`; 11 Chromium UI checks with a mocked API, 10 CRM helper tests/regression tests, and production build passed.

## 3. Android CRM

- [x] 3.1 Add the `客户与业务` entry under the Company tab and implement customer/business list switching and customer search/filter behavior.
- [x] 3.2 Implement customer profile with mall membership fields, online orders, and linked offline businesses; support record-type filtering.
- [x] 3.3 Implement founder-only one-at-a-time online order entry plus order edit/delete from the customer profile; hide all write controls from non-founders and enforce write authorization on the server.
- [x] 3.4 Implement the shared offline form for single-customer profile entry and searchable multi-customer business-list entry, including shared fields and per-customer details.
- [x] 3.5 Implement impact-scoped edit/removal from customer profiles and whole-business edit/delete from the business list with affected-customer confirmation.
- [x] 3.6 Add App verification for ineligible customer selection, non-founder read-only UI, and server permission errors. App PR reported debug build/unit/instrumentation verification and 6/6 UI cases passed; local follow-up fixes have not been rerun.

## 4. API and integration documentation

- [x] 4.1 Create the CRM requirement baseline and initial API/database design in `docs/requirements/11-crm-management.md`, `docs/backend/api-design.md`, and `docs/backend/database-design.md`.
- [x] 4.2a Update OpenAPI/Swagger summaries and request/response schemas for implemented Web/App customer and online-order endpoints (backend PR 1).
  - 测试证据：`python manage.py spectacular --file /tmp/schema.yml --validate` → 通过；`docs/backend/api-design.md` 与 `docs/backend/database-design.md` 已同步导入映射、空值语义、筛选与审计实现。
- [x] 4.2b Update OpenAPI/Swagger summaries and schemas for offline-business endpoints (backend PR 2).
- [x] 4.3 Validate the parser against a populated mall export and confirm raw-state mapping and import result semantics. Blank membership cells are confirmed to preserve prior values per field.
  - 验证证据：使用生活化测试数据（`backend/apps/crm/test_data/mall_export_6_customers_20_orders.xlsx`）导入 20 条非空数据行，得到 6 个客户、20 个订单、0 条无效行；表头乱序按列名匹配，原始订单/支付状态、日期、数字/小数/0 金额与空会员列保留均通过，见 `backend/apps/crm/tests.py::ImportApiTests::test_life_sample_import_matches_six_customers_and_twenty_orders`。
- [ ] 4.4 Perform Web/API/App integration verification and record results in the implementation PR and final test report.

生活化测试数据（6 客户 / 20 订单）已用于完成 4.3 的首轮导入核验：20 条非空数据行全部导入有效、0 错误行。完整的 Web 浏览器到 API 与 App 到 API 联调仍归 4.4 待办；导入 PR 检查仅为历史证据，本工作区的后续修复已由新增回归测试覆盖。

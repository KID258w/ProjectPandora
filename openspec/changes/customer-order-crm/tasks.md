# Tasks

Issue: [#73](https://github.com/KID258w/ProjectPandora/issues/73).

## 1. Backend CRM data and services

- [ ] 1.1 Add CRM customer, online order, offline business, and customer-link models and migrations with unique order number, unique mall username, non-negative amount checks, foreign-key behavior, and query indexes.
- [ ] 1.2 Implement Excel header validation, row parsing, account matching/customer creation, order upsert, member-profile update, duplicate-row handling, and row-level result reporting.
- [ ] 1.3 Implement customer and online-order serializers/services, server-side list search and filters, CRUD, and deletion behavior.
- [x] 1.4 Implement offline business creation/edit/delete and customer-specific relation edit/removal with transactional eligibility checks and orphan cleanup.
- [ ] 1.5 Add Web endpoints using existing administrator auth/permissions and App read/write endpoints with founder-only mutation enforcement.
- [ ] 1.6 Add backend verification for import successes/errors, unique order conflicts, membership eligibility, relationship scope, physical deletion, and App role authorization.

## 2. Web administration console

- [x] 2.1 Add the customer navigation group and customer information list with name/username/phone search, membership and real-name filters, and verified-customer-first ordering.
- [x] 2.2 Implement customer details with imported mall profile information and a searchable/filterable online order list.
- [x] 2.3 Implement Excel import feedback including processed counts and source-row validation errors.
- [x] 2.4 Implement customer and online-order edit/delete flows with clear cascade warnings, following existing Web administrator permissions and presentation patterns.
  - Web evidence: `docs/test/msy-issue73-web-report.md`; 11 Chromium UI checks with a mocked API, 10 CRM helper tests/regression tests, and production build passed.

## 3. Android CRM

- [ ] 3.1 Add the `客户与业务` entry under the Company tab and implement customer/business list switching and customer search/filter behavior.
- [ ] 3.2 Implement customer profile with mall membership fields, online orders, and linked offline businesses; support record-type filtering.
- [ ] 3.3 Implement founder-only one-at-a-time online order entry from the current customer profile; hide all write controls from non-founders.
- [ ] 3.4 Implement the shared offline form for single-customer profile entry and searchable multi-customer business-list entry, including shared fields and per-customer details.
- [ ] 3.5 Implement impact-scoped edit/removal from customer profiles and whole-business edit/delete from the business list with affected-customer confirmation.
- [ ] 3.6 Add App verification for ineligible customer selection, non-founder read-only UI, and server permission errors.

## 4. API and integration documentation

- [x] 4.1 Create the CRM requirement baseline and initial API/database design in `docs/requirements/11-crm-management.md`, `docs/backend/api-design.md`, and `docs/backend/database-design.md`.
- [x] 4.2a Update OpenAPI/Swagger summaries and request/response schemas for implemented Web/App customer and online-order endpoints (backend PR 1).
  - 测试证据：`python manage.py spectacular --file /tmp/schema.yml --validate` → 通过；`docs/backend/api-design.md` 与 `docs/backend/database-design.md` 已同步导入映射、空值语义、筛选与审计实现。
- [ ] 4.2b Update OpenAPI/Swagger summaries and schemas for offline-business endpoints (backend PR 2).
- [ ] 4.3 Validate the parser against the actual mall export and confirm raw-state mapping, blank-field behavior, and import result semantics.
- [ ] 4.4 Perform Web/API/App integration verification and record results in the implementation PR and final test report.

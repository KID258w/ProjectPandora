# Tasks

Issue: #73（https://github.com/KID258w/ProjectPandora/issues/73）

## 1. Backend CRM data and services

- [x] 1.1a Add CRM customer and online-order models and migrations with unique order number, unique mall username, non-negative amount checks, foreign-key behavior, and query indexes (backend PR 1).
  - 测试证据：迁移 `backend/apps/crm/migrations/0001_initial.py`、`backend/apps/accounts/migrations/0015_alter_adminauditlog_module_and_more.py`；`python manage.py makemigrations --check --dry-run` → `No changes detected`。
- [ ] 1.1b Add offline business and customer-link models with non-negative amount checks, foreign-key behavior, and query indexes (backend PR 2).
- [x] 1.2 Implement Excel header validation, row parsing, account matching/customer creation, order upsert, member-profile update, duplicate-row handling, and row-level result reporting.
  - 测试证据：`backend/apps/crm/tests.py::ImportApiTests` 覆盖自动建档/匹配、订单新增与更新、同文件重复编号最后有效行胜出、无效行行号与原因、结构错误整体拒绝、状态映射和可选列；`python -m pytest apps/crm/tests.py -q` → `16 passed`。
- [x] 1.3 Implement customer and online-order serializers/services, server-side list search and filters, CRUD, and deletion behavior.
  - 测试证据：`backend/apps/crm/tests.py::CustomerApiTests`、`OrderApiTests` 覆盖实名优先排序、关键词搜索、会员/实名筛选、订单状态/支付/金额/时间范围筛选、修改/删除级联与 `404`。
- [ ] 1.4 Implement offline business creation/edit/delete and customer-specific relation edit/removal with transactional eligibility checks and orphan cleanup.
- [x] 1.5a Add Web customer/online-order endpoints using existing administrator auth/permissions and App customer/order read endpoints with founder-only single online-order creation (backend PR 1).
  - 测试证据：`CustomerApiTests.test_customer_permissions`、`OrderApiTests.test_order_permissions_and_missing_customer`、`AppCrmTests` 覆盖管理员/业务账号隔离、非创始人写入 `403`、重复订单号 `409` 与客户自动关联。
- [ ] 1.5b Add App offline-business read/write endpoints with founder-only mutation enforcement (backend PR 2).
- [x] 1.6a Add backend verification for import successes/errors, order de-duplication/upsert, status mapping, search/filter conditions, physical deletion, and App role authorization (backend PR 1).
  - 测试证据：`python -m pytest apps/crm/tests.py -q` → `16 passed`；全量 `python -m pytest -q` → `711 passed`。
- [ ] 1.6b Add backend verification for membership eligibility, multi-customer relationship scope, per-customer detail isolation, and offline cascade deletion (backend PR 2).

## 2. Web administration console

- [ ] 2.1 Add the customer navigation group and customer information list with name/username/phone search, membership and real-name filters, and verified-customer-first ordering.
- [ ] 2.2 Implement customer details with imported mall profile information and a searchable/filterable online order list.
- [ ] 2.3 Implement Excel import feedback including processed counts and source-row validation errors.
- [ ] 2.4 Implement customer and online-order edit/delete flows with clear cascade warnings, following existing Web administrator permissions and presentation patterns.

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

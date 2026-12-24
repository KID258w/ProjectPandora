# Tasks

## Backend

- [x] Add CRM authorization model, migration, validation and grant expiry cleanup.
- [x] Add founder-only grant list/create/revoke APIs and audit entries.
- [x] Record creator IDs for App-created orders and offline businesses; keep follow-up creator immutable.
- [x] Apply grant and creator checks to every App CRM list, detail, create, update, delete and relationship endpoint.
- [x] Filter customer and shared-business responses to prevent customer-scope data leakage.
- [x] Add CRM-specific staff candidates so global CRM employees can assign staff across the company without broadening task APIs.

## Android App

- [x] Add the founder-only “授权客户信息” entry below “标签管理” and implement grant list, create and revoke flows.
- [x] Show the CRM entry to employees with active grants and scope customer/business screens to their grants.
- [x] Show edit/delete controls only for records the active permission allows; keep backend errors clear when a grant expires during use.
- [x] Use CRM-specific employee choices in offline-business forms; global CRM employees can select company-wide staff without widening task assignment.

## Documentation and verification

- [x] Synchronize CRM requirements, API design, database design and Android CRM guide.
- [x] Add and run backend API tests for global, scoped, owner, unrelated-customer, start/end, expiry, revoke and no-grant scenarios.
- [ ] Manually verify Android global/scoped CRM visibility, write controls, revocation and expiry flows with real App accounts.

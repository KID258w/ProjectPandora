# Proposal

## Why

App CRM is currently available only to the founder. The founder needs to delegate either full CRM work or time-limited work for one customer while keeping unrelated customers and records protected.

## What Changes

- Add a founder-only “授权客户信息” entry under “标签管理” on the App “我的” page, with a list of current grants and create/revoke actions.
- Support a permanent global CRM grant that gives an employee the founder-level CRM customer, order, offline-business, follow-up, and CRUD capabilities.
- Support a time-bounded grant for one customer. The employee can view that customer and related records, create orders, single-customer offline businesses and follow-ups, and edit/delete only records they created.
- Keep customer profile editing/deletion and multi-customer business creation/maintenance unavailable to customer-scoped employees.
- Enforce grant scope and creator ownership on the backend and expose only authorized customer data in App lists and details.
- Delete expired customer grants and deny their requests immediately after the configured end time.

## Non-Goals

- Changing Web CRM authorization or any non-CRM App permission.
- Allowing employees with global CRM access to grant permissions to other employees.
- Allowing customer-scoped employees to create or modify customer profiles or multi-customer businesses.
- Retaining expired grants in the authorization list or creating a new authorization history product.

## Impact

- Android App: founder authorization list and forms; CRM entry visibility and scoped customer/business views.
- Django backend: authorization model, CRUD endpoints for grants, row-level permission checks, creator tracking and expiry cleanup.
- Database: new CRM authorization rows and creator references for orders and offline businesses.
- Documentation: CRM requirement, App API design, database design and Android CRM guide.
- Existing Web CRM permissions remain unchanged.

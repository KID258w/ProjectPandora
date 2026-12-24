# Design

## Context

The current App CRM backend admits only active founders. This change adds CRM-specific delegation without changing the business-role or organization-wide permission model. The founder remains the only person who manages grants.

## Authorization Model

Use two grant scopes:

- `global`: a permanent grant for one employee. The employee receives the founder-level CRM capabilities over all customers and records. It has no end time and remains effective until the founder deletes it.
- `customer`: a grant for one employee and one CRM customer. It requires `starts_at` and `ends_at`, interpreted in `Asia/Shanghai` with the interval `[starts_at, ends_at)`. Access is denied before `starts_at` and at/after `ends_at`. Future grants remain in the founder's list with `status=pending`; expired rows are physically removed and omitted.

The founder always has global access. A current global grant supersedes customer scoping for that employee. Multiple active customer grants give access to the union of those customers. A revoked global grant does not remove separate active customer grants.

### Permission behavior

| Operation | Founder / global CRM grant | Active single-customer grant |
|---|---|---|
| View customer profile and related records | All customers | Granted customer only |
| Create customer profile | Yes | No |
| Edit or delete customer profile | Yes | No |
| Create online order | Any customer | Granted customer only |
| Create offline business | One or many customers | Granted customer only, from that profile |
| Create follow-up | Any customer | Granted customer only |
| Edit/delete order, business or follow-up | Any record | Only records created by the current employee and belonging to the granted customer |
| Create or edit a multi-customer business | Yes | No |
| Manage CRM grants | Founder only | No |

For a shared business linked to an authorized customer and other customers, a scoped employee can see shared event fields and the granted customer's detail. Responses must omit other customers' identities and customer-specific values. A scoped employee cannot use the multi-customer business form or candidate endpoint.

An employee without a current grant does not see the CRM entry and receives `403` from App CRM APIs. Frontend visibility is only presentation; each backend request checks the grant, customer scope, record creator where applicable, and employee active state.

### Ownership rules

- Set the record creator from the authenticated App account on App order, offline-business and follow-up creation. Ignore client-supplied creator IDs.
- Follow-ups already have `created_by_id`. Add nullable `created_by_id` references to online orders and offline businesses. Excel-imported orders and historical records whose App creator cannot be recovered have no App creator.
- A scoped employee may edit/delete an order, offline business or follow-up only when its `created_by_id` matches that employee and the record is within the granted customer scope. Records without a known creator are read-only to scoped employees.
- Global grants may edit/delete records regardless of creator. Customer profiles remain read-only to scoped employees even when the employee created related records.
- When a customer grant expires or is revoked, all operations requiring that customer grant stop, including edits/deletes of that employee's earlier records.

## Founder UI and API

The grant form selects one non-founder employee from a searchable organization tree. Customer scope provides keyword search by name, mall username or phone number, while retaining the selected customer when search results change.

Place “授权客户信息” immediately below “标签管理” in the founder's “我的” page. The page lists permanent global grants and non-expired customer grants, showing employee, grant type, customer when applicable, effective period, and pending/active state. The founder can create a grant or delete it to revoke access. Expired customer grants disappear after deletion.

Proposed endpoints:

- `GET /api/v1/app/crm/access/`: available to active App users; returns whether CRM is available, whether access is global, active customer IDs, and founder grant-management capability. No grant returns `has_access=false` and an empty ID list.
- `GET /api/v1/app/crm/authorizations/`: founder-only paginated list of permanent, active and future grants; future customer grants have `status=pending`.
- `POST /api/v1/app/crm/authorizations/`: founder-only creation; accepts `employee_id`, `scope`, and, for customer scope, `customer_id`, `starts_at`, and `ends_at`.
- `DELETE /api/v1/app/crm/authorizations/{authorization_id}/`: founder-only revocation; returns `204`.

Global grants reject customer and time fields. Customer grants require exactly one customer and a valid start/end interval. The client cannot set the granting founder or record creator.

Existing CRM routes retain their shape. Customer list and detail queries are filtered by active scope. Customer-nested order, business and follow-up routes check the customer ID. Offline-business list/detail responses for scoped employees are limited to associated businesses and redact unrelated customers' detail. Business-list creation and customer-candidate search require global access.

## Data Model

Add `crm_authorization` with:

- `employee_id`: employee receiving access.
- `scope`: `global` or `customer`.
- `customer_id`: null for global grants, required for customer grants.
- `starts_at`, `ends_at`: null for global grants; required for customer grants.
- `granted_by_id`: founder who created the grant.
- `created_at`: grant creation time.

Add nullable `created_by_id` foreign keys on `crm_online_order` and `crm_offline_business`. Backfill records when a successful App CRM creation audit identifies the object and creator; leave other historical rows null. App-created orders and offline businesses store the authenticated creator. Add indexes for employee/scope, employee/customer and authorization end time, plus creator indexes used by scoped write checks.

Delete a customer grant immediately when the founder revokes it or the expiration cleanup runs. Permission evaluation also checks the time interval on every request so cleanup scheduling cannot extend access past `ends_at`.

## Migration and Rollout

1. Add the authorization table and nullable creator fields without changing existing founder behavior.
2. Deploy backend grant checks and founder grant endpoints before exposing the App controls.
3. Enable the “授权客户信息” screen and show CRM entry to employees with active grants.
4. Verify global, customer-scoped, ownership, expiry, revocation and no-grant cases before rollout.

## Risks

- Customer-scoped access must redact other customers from shared-business responses, not only hide UI controls.
- Historical order/business creators may be unknown; such records remain read-only to scoped employees.
- Request-time checks enforce the exact end time independently. Expired grants are removed during CRM access checks and by `python manage.py cleanup_crm_authorizations` for scheduled maintenance.

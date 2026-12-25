# Design

## Context

The CRM is an internal staff tool spanning the existing Vue Web administration console, Kotlin Android app, Django REST backend, and MySQL database. Mall customers are not Pandora employee accounts. Mall orders originate from an Excel export or one-at-a-time App entry. Offline services are entered after completion and may serve multiple customers, with shared activity data and per-customer transaction details.

The complete product rules are in `docs/requirements/11-crm-management.md`. This document defines the proposed service and persistence shape for that confirmed scope. Proposed paths and field names must be synchronized with Swagger when implemented.

## Goals / Non-Goals

**Goals:**

- Keep one CRM customer record per assumed unique mall username.
- Make Excel import idempotent for order number and expose row errors.
- Keep shared offline business fields separate from customer-specific values.
- Enforce existing Web administrator authorization and App founder-only writes.
- Preserve unrelated customer links when one customer or one relation is removed.

**Non-Goals:**

- Customer login, shopping, payment, ticketing, or booking.
- Web changes to its current administrator authentication or permission model.
- App customer creation, Excel import, offline payment state, or per-business-type schema extensions.
- New CRM audit retention beyond the existing Web/App audit behavior.

## Architecture and Authorization

- Add a `crm` backend app (or use the repository's current app organization if an equivalent module exists). Keep customer, online-order, offline-business, and relationship rules in backend services/serializers rather than duplicating rules in clients.
- Web CRM uses the current `/api/v1/admin/` authentication and `IsAdministrator` authorization. It follows existing administrator write permissions and existing audit behavior. Do not require `business_role=founder` for Web operations.
- Android uses `/api/v1/app/` and business account authentication. Reads are available to authenticated business accounts. Every write endpoint checks that the active account has `business_role=founder`; UI hiding is only a presentation rule.
- Customer and CRM business data are visible across business accounts in the App. This change does not apply department/team data scoping.
- The Android client obtains its write capability from authenticated role state, while the backend remains authoritative. No separate client-supplied role or actor ID is trusted.

## Proposed API Contract

The detailed route table is added to `docs/backend/api-design.md`. The following route families are the design baseline:

### Web administration

- `GET /api/v1/admin/crm/customers/`: paginated customer list; `keyword`, `membership`, and `real_name` filters.
- `POST /api/v1/admin/crm/orders/import/`: multipart Excel import; returns counts and row-level validation errors.
- `GET /api/v1/admin/crm/customers/{id}/`: customer profile and membership data.
- `PATCH, DELETE /api/v1/admin/crm/customers/{id}/`: edit or physically delete a customer under existing admin rules.
- `GET, POST /api/v1/admin/crm/customers/{id}/orders/`: list/filter or create a customer order.
- `GET, PATCH, DELETE /api/v1/admin/crm/orders/{id}/`: inspect, edit, or delete a mall order.

### Android business app

- `GET /api/v1/app/crm/customers/` and `GET /api/v1/app/crm/customers/{id}/`: browse customers and profiles.
- `GET, POST /api/v1/app/crm/customers/{id}/orders/`: read orders or create one order for the path customer.
- `GET /api/v1/app/crm/customers/{id}/offline-businesses/`: read offline business records associated with the profile.
- `GET, POST /api/v1/app/crm/offline-businesses/`: list records or create one shared business with its customer detail list.
- `GET, PATCH, DELETE /api/v1/app/crm/offline-businesses/{id}/`: read, edit shared fields, or delete the whole business.
- `PATCH, DELETE /api/v1/app/crm/offline-businesses/{id}/customers/{customer_id}/`: edit that customer's detail or remove only that association.
- `GET /api/v1/app/crm/eligible-customers/?keyword=...`: searchable active, real-name member candidates for an offline form.

Customer/order list endpoints use the existing pagination and response envelope. Date/time values use ISO 8601 and `Asia/Shanghai` display rules. Search and filters are composed server-side and bounded by pagination.

## Data Model

Physical table and column proposals are listed in `docs/backend/database-design.md`.

1. `crm_customer`: a mall customer, independent of `accounts_user`. `mall_username` is the assumed unique external identity. Stores the mall profile fields and timestamps.
2. `crm_online_order`: one order belonging to one CRM customer. `order_number` has a global unique constraint. Contains order/transaction number, goods, amounts, raw detailed order/payment status text, order time, recipient, shipping address, carrier, and tracking number. The order filter groups known normal statuses as `normal` and every other source status as `other`; payment filters remain `paid/unpaid`. These filters do not replace stored/displayed status text.
3. `crm_offline_business`: shared business/activity data, one principal staff `User`, many participant staff users, type, name, occurrence time, description, and timestamps.
4. `crm_business_customer`: unique link between one offline business and one customer, containing that customer's quantity/headcount, amount, note, and timestamps. Amount is non-negative and allows zero.

Membership validity is derived from the latest imported expiry date, not a separate state column: an expiry date on or after the current `Asia/Shanghai` date is active; a past date is expired; a missing expiry date indicates no current membership. A customer with a real name and active membership is eligible for a new offline association.

## Import and Consistency

- Accept only the supported Excel template/workbook structure. Validate the header mapping before processing data rows.
- Parse and validate rows before applying them. A missing mall username or required order value is a row error. A structurally unreadable workbook is rejected without writes.
- Process valid rows transactionally per row and return the source row number, order number when available, result (`created`, `updated`, `skipped`, `invalid`), and a readable validation reason. Partial success is explicit; do not silently drop rows.
- Stream the `.xlsx` worksheet in read-only mode. Accept at most 50,000 nonblank order rows and reject an oversized file or row count before any database write. The file-size limit defaults to 100 MiB through `CRM_IMPORT_MAX_FILE_BYTES`; keep the Web client and production reverse-proxy limits synchronized if the setting changes.
- Match customers by normalized exact `mall_username` (trim surrounding whitespace only); do not merge customers by name or phone. Update existing customer profile fields only when the imported cell has a value; blank cells preserve prior values, while numeric `0` remains a valid update. New customers retain `NULL` for blank fields. A user-name rename is not auto-merged.
- Enforce the global order-number unique constraint in the database and handle concurrent import/manual-create collisions with an update or a conflict response according to source. Within one file, the last valid occurrence of a duplicate order number wins.
- For a customer appearing on multiple rows, apply each nonblank profile value from the latest valid row carrying it; blank cells preserve existing values and numeric `0` remains valid. Retain existing online orders not present in the new file.
- Manual App order creation rejects a duplicate order number with `409`; later Web import updates that order according to the import rule.

## Offline Business Relationship and Deletion

- Create the business and all customer links in one database transaction. Revalidate every customer as real-name and membership-active inside the transaction.
- Shared fields are edited on the business record and appear to every linked customer. Customer-specific fields are edited only on their through row.
- Removing one customer's link removes only that link and its customer-specific data. If no links remain, delete the orphan business. Deleting the whole business removes all links.
- Deleting a customer physically deletes its online orders and through rows. A shared business remains when other customer links remain; an orphan business is removed.
- Use explicit confirmation UX on customer and whole-business deletion. Whole-business deletion confirms the affected customer count.

## Error Handling and Security

- `400` for workbook/field validation, `401` for missing or invalid authentication, `403` for a non-founder App write, `404` for inaccessible/missing records, and `409` for duplicate manual order numbers or uniqueness races.
- Do not trust client-supplied user IDs for the actor. The backend takes the acting employee from the token and checks App founder role on every mutation.
- Apply customer-level authorization before nested order or business access. Do not return customer records outside the caller's allowed product scope; for this change App visibility is all CRM customers.
- Customer names, phone numbers, shipping addresses, and order details are business personal data. Restrict API access to authenticated admin/business accounts and do not write full address/phone or imported row data to routine logs.

## Open Implementation Checks

- Verified against the populated life-like export (6 customers / 20 orders): all 20 nonblank rows import successfully with raw order/payment status text, date-only/date-time strings, numeric integer/float amounts, zero values, and blank membership cells preserving prior values. Keep validating future exports for 用户名称 uniqueness and unexpected new statuses.

- The product assumption is that mall username is unique and stable. If sample data disproves this, stop matching by that field and obtain a confirmed key before implementation proceeds.
- Existing Web audit behavior and whether its log already captures import and CRUD operations should be confirmed during integration; this change does not establish a new retention policy.

## Migration Plan

1. Add the customer, order, offline business, and business-customer tables with foreign keys, uniqueness, check constraints, and indexes.
2. Deploy backend migrations and API support before enabling the Web import button and App navigation.
3. Import initial customer/order data through the Web UI and review invalid-row results and counts against the source workbook.
4. Deploy/enable Web and App CRM screens after API integration. Existing account, task, attachment, contract, and log data are not migrated or modified.

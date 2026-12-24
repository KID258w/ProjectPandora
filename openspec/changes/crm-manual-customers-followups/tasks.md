# Tasks

## 1. Backend CRM model and API

- [x] 1.1 Add customer and order source fields; make mall username nullable while keeping non-null values unique.
- [x] 1.2 Backfill customer sources and classify existing App orders from matching App create-audit records; leave other legacy orders on the `mall_import` default.
- [x] 1.3 Remove real-name and membership checks from offline-business customer association and search.
- [x] 1.4 Add customer follow-up model, migration, serializers, list/create/update/delete endpoints, and authenticated creator assignment.
- [x] 1.5 Implement required manual display name and optional contact phone/profile note; keep cross-source customer records separate.
- [x] 1.6 Resolve legacy order classification: App CRM create-audit evidence marks App orders; unmarked historical orders remain `mall_import`.
- [x] 1.7 Mark App-entered orders as `app_manual`, including orders linked to an App-manual customer, and exclude them from Web CRM queries.
- [x] 1.8 Add founder-only source-scoped customer profile PATCH and follow-up PATCH/DELETE endpoints; preserve follow-up creator on edit.

## 2. Android CRM

- [x] 2.1 Add founder customer-profile creation from the customer list; allow profiles without a mall account or membership.
- [x] 2.2 Allow any existing customer profile in offline-business forms.
- [x] 2.3 Add the customer follow-up list and create flow, with the action beside customer business creation.
- [x] 2.4 Display follow-up employee from the server response and keep association note as optional free text.
- [x] 2.5 Keep one-at-a-time online order entry available from an App-manual customer profile.
- [x] 2.6 Add a founder-only customer delete action beside profile editing and permanent-delete confirmation for both customer sources.
- [x] 2.7 Route customer deletion through model cascades and the existing offline-business cleanup signal so shared businesses retain their other customer links.
- [x] 2.8 Add founder-only customer profile editing and follow-up edit/delete controls, including permanent-delete confirmation.

## 3. Web CRM data scope

- [x] 3.1 Restrict Web customer and order responses to mall-imported data.
- [x] 3.2 Scope Web detail, edit, delete, and order maintenance endpoints to `mall_import` records.

## 4. Documentation and integration

- [x] 4.1 Sync the CRM main spec from this delta and keep API/database/App docs aligned.
- [x] 4.2 Review source-scoped endpoints, offline candidate query, follow-up creator handling, and delete cascade; run static configuration and compile checks (no test suite run).

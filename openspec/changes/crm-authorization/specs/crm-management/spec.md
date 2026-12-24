## Purpose

Specify founder-managed App CRM grants, customer scope, record ownership and expiry behavior.

## MODIFIED Requirements

### Requirement: Authorized users can view and maintain online orders

Web customer details MUST show imported mall profiles and orders under existing Web permissions. In App, founders and employees with a global CRM grant can view and maintain all orders. A customer-scoped employee can view and create orders only for the granted customer, and can edit or delete only orders they created while the grant is active.

#### Scenario: Filter an online order list
- **GIVEN** an authorized user can access a customer with orders containing different products, transaction numbers, states, amounts, and order times
- **WHEN** the user searches and filters the order list
- **THEN** results match the supplied search and filter criteria and remain within the user's customer scope

#### Scenario: Display detailed statuses while keeping coarse filters
- **GIVEN** orders have detailed source values such as `已完成`, `已退款`, `售后中`, or `已关闭`
- **WHEN** an authorized user views or filters the order list
- **THEN** the list displays source status text unchanged and groups statuses only for filtering

#### Scenario: Create one online order from an App customer profile
- **GIVEN** a founder or employee with an active grant can access a customer profile
- **WHEN** the user submits a valid online order
- **THEN** the order is associated with that customer and stores the authenticated creator
- **AND** the customer's order list is refreshed

#### Scenario: Reject a duplicate manually entered order number
- **GIVEN** an online order number already exists
- **WHEN** an authorized App user attempts to create another order with that number
- **THEN** the system rejects the request and identifies the existing-order conflict

#### Scenario: Edit an online order from an App customer profile
- **GIVEN** a founder or global-grant employee opens an order, or a scoped employee opens an order they created for the granted customer
- **WHEN** the user edits and saves its fields
- **THEN** the order is updated without changing its customer

#### Scenario: Delete an online order from an App customer profile
- **GIVEN** a founder or global-grant employee selects an order, or a scoped employee selects an order they created for the granted customer
- **WHEN** the user confirms deletion
- **THEN** the order is permanently deleted
- **AND** the backend rejects a scoped employee's attempt to delete another employee's order

#### Scenario: Keep another employee's order read-only
- **GIVEN** a customer-scoped employee views an order created by another employee or with no known creator
- **WHEN** the employee attempts to edit or delete that order
- **THEN** the backend rejects the operation

### Requirement: App users can record a shared offline business for multiple customers

The App MUST allow founders and global-grant employees to create single-customer and multi-customer offline businesses. A customer-scoped employee MUST create an offline business only from the granted customer's profile, linked only to that customer. Customer candidates and business-list creation require global CRM access.

#### Scenario: Enter a single-customer business from a profile
- **GIVEN** an authorized user opens a customer profile
- **WHEN** the user records an offline business from that profile
- **THEN** the customer is preselected and locked
- **AND** the business stores the authenticated creator and immutable `customer_profile` entry source

#### Scenario: Keep the customer fixed for a profile-origin business
- **GIVEN** a business was created from a customer profile
- **WHEN** an authorized user edits the business or calls a customer-link endpoint
- **THEN** the original customer association can be retained and its detail fields can be edited when the user has write access
- **AND** attempts to add or remove a customer association are rejected

#### Scenario: Enter a multi-customer business from the business list
- **GIVEN** a founder or global-grant employee opens the App business list
- **WHEN** the user selects multiple existing customers, enters shared business fields and each customer's detail, then saves
- **THEN** the system creates one shared business and a separate detail for each selected customer
- **AND** the business stores the authenticated creator and immutable `business_list` entry source

#### Scenario: Change customers on a business-list-origin business
- **GIVEN** a business was created from the business list
- **WHEN** a founder or global-grant employee edits its customer detail collection
- **THEN** customers can be added or removed while at least one association remains
- **AND** remaining customer details are preserved

#### Scenario: Associate an App-only customer with offline business
- **GIVEN** a user has global CRM access or an active grant for the App-only customer
- **WHEN** the user associates that customer with an allowed new offline business
- **THEN** the customer can be associated without a membership eligibility check

#### Scenario: Deny multi-customer creation with customer scope
- **GIVEN** an employee has only a customer-scoped grant
- **WHEN** the employee requests business-list creation or all-customer candidate search
- **THEN** the backend rejects the request without exposing unrelated customers

### Requirement: Offline business edits and deletion preserve the selected impact scope

App mutations MUST preserve whether an operation applies to one customer relationship or the whole shared business. Founders and global-grant employees can maintain all businesses. A customer-scoped employee can edit or delete only a business they created for the granted customer. Shared-business responses to scoped employees MUST omit other customers' identities and details.

#### Scenario: Edit a customer-specific detail
- **GIVEN** an offline business has customer details
- **WHEN** a global-grant user edits a detail, or its creator edits their own business under an active customer grant
- **THEN** only the permitted customer detail changes and unrelated details remain unchanged

#### Scenario: Remove one customer from a shared business
- **GIVEN** a shared business has other customer associations
- **WHEN** a founder or global-grant employee removes one customer
- **THEN** only that customer's association and detail are deleted
- **AND** the business remains visible to its other customers

#### Scenario: Delete a single-customer business from its profile
- **GIVEN** an offline business has exactly one associated customer
- **WHEN** its creator with active customer scope, a global-grant employee, or the founder confirms deletion
- **THEN** the system deletes the whole business and its customer detail

#### Scenario: Delete a whole shared business
- **GIVEN** an offline business is associated with multiple customers
- **WHEN** a founder or global-grant employee confirms whole-business deletion
- **THEN** the system removes the business and all customer details
- **AND** the confirmation identifies the number of affected customers

#### Scenario: Delete a customer while retaining a shared business for others
- **GIVEN** a customer with orders is linked to a shared offline business
- **WHEN** a founder or global-grant employee deletes the customer
- **THEN** that customer's profile, orders and business link are deleted
- **AND** the shared business and other customers' details remain

#### Scenario: Show only authorized customer details on a shared business
- **GIVEN** a business links the granted customer and other customers
- **WHEN** a customer-scoped employee views the business
- **THEN** shared business fields and the granted customer's detail are returned
- **AND** other customers' identities and details are omitted

#### Scenario: Edit or delete only a business created by the employee
- **GIVEN** a customer-scoped employee views a business associated with the granted customer
- **WHEN** the employee edits or deletes it
- **THEN** the operation succeeds only if the employee is the stored creator and the grant is still active

### Requirement: App users can create customer follow-up records

Each App customer profile MUST show follow-up records and a create action beside customer business creation. Global CRM access allows create, edit and delete for all follow-ups. A customer-scoped employee can create a follow-up for the granted customer and edit/delete only follow-ups they created. The authenticated creator MUST remain immutable.

#### Scenario: Create a customer follow-up
- **WHEN** an authorized user submits a title, follow-up time, body and optional association note from a customer profile
- **THEN** the record is linked to that customer and the authenticated employee is stored as follow-up creator
- **AND** the association note remains free text

#### Scenario: Edit a customer follow-up
- **GIVEN** a global-grant user opens any follow-up or a scoped employee opens their own follow-up for the granted customer
- **WHEN** the user updates and saves its fields
- **THEN** the record is updated and remains attached to the same customer
- **AND** the original creator remains unchanged

#### Scenario: Delete a customer follow-up
- **GIVEN** a global-grant user selects any follow-up or a scoped employee selects their own follow-up for the granted customer
- **WHEN** the user confirms deletion
- **THEN** that follow-up is permanently deleted and other customer records remain unchanged

#### Scenario: Keep another employee's follow-up read-only
- **GIVEN** a customer-scoped employee views a follow-up created by another employee
- **WHEN** the employee attempts to edit or delete it
- **THEN** the backend rejects the operation

### Requirement: App founders can edit customer profiles

The App MUST allow founders and employees with global CRM authorization to edit customer profile fields by source. A customer-scoped employee can view the granted customer but MUST NOT edit the profile. Customer source and mall username remain immutable.

#### Scenario: Edit an App-manual customer profile
- **GIVEN** a founder or global-grant employee opens an App-manual customer profile
- **WHEN** the user edits and saves the profile
- **THEN** the display name, phone and note can be changed without changing the customer source

#### Scenario: Edit a mall-imported customer profile
- **GIVEN** a founder or global-grant employee opens a mall-imported customer profile
- **WHEN** the user edits and saves the real name or membership fields
- **THEN** the profile fields change while the mall username and source remain unchanged
- **AND** later Excel import behavior remains unchanged

#### Scenario: Deny customer profile edits under customer scope
- **GIVEN** an employee has only a customer-scoped grant
- **WHEN** the employee attempts to update the granted customer's profile
- **THEN** the backend rejects the update

### Requirement: App-manual customers can have App-only online orders

The App MUST allow founders, global-grant employees and customer-scoped employees to create one-at-a-time orders under customers within their grant scope. App-origin orders MUST remain outside Web CRM customer and order queries.

#### Scenario: Record an order under an App-manual customer
- **GIVEN** an authorized user opens an App-manual customer profile
- **WHEN** the user enters an online order
- **THEN** the order is associated with that profile and the authenticated creator is recorded
- **AND** Web CRM does not return the App-origin order

### Requirement: App founders can delete customer profiles beside profile editing

The App MUST allow only the founder and employees with global CRM authorization to delete a customer profile. Customer-scoped employees MUST NOT delete customer profiles. Existing cascade and shared-business preservation behavior MUST remain.

#### Scenario: Delete a customer of either source from the App
- **GIVEN** a founder or global-grant employee opens a customer profile created by Web import or App entry
- **WHEN** the user confirms permanent deletion
- **THEN** the customer, its orders, follow-ups and offline-business links are deleted
- **AND** shared businesses with other customers remain while orphaned businesses are removed

#### Scenario: Deny customer deletion under customer scope
- **GIVEN** an employee has only a customer-scoped grant
- **WHEN** the employee attempts to delete the granted customer
- **THEN** the backend rejects the operation

### Requirement: CRM write permissions follow each client's existing authorization boundary

Web CRM MUST keep existing administrator authorization. App CRM grants are managed only by the founder. An employee sees the CRM entry and can call CRM APIs only while they are an active founder or have a current grant. Global grants provide full CRM scope; customer grants provide access to one customer and the operations defined for that scope.

#### Scenario: Use existing Web administrator authorization
- **GIVEN** a Web account is authenticated and authorized under existing administrator rules
- **WHEN** it reads or writes CRM data through Web administration
- **THEN** existing Web permissions and audit behavior apply

#### Scenario: Allow active founders to use App CRM
- **GIVEN** an active founder business account uses App CRM
- **WHEN** it queries or creates, edits or deletes a CRM record
- **THEN** the client exposes the CRM entry and the backend allows the request

#### Scenario: Deny all App CRM access to non-founders
- **GIVEN** a non-founder business account has no current CRM grant
- **WHEN** it views the company work screen or directly requests an App CRM endpoint
- **THEN** it does not see the CRM entry and the backend rejects the request with `403`

#### Scenario: Use founder or global CRM access
- **GIVEN** an active founder or employee with a global CRM grant uses App CRM
- **WHEN** the account opens CRM or calls a CRM API
- **THEN** it can access all customers and records and perform global CRM operations

#### Scenario: Restrict an employee to granted customers
- **GIVEN** an employee has active customer grants and no global grant
- **WHEN** the employee lists customers and related records
- **THEN** only granted customers and permitted related data are returned

#### Scenario: Deny access after expiry or revocation
- **GIVEN** a customer grant has expired or the founder has revoked it
- **WHEN** the employee opens CRM or calls an API requiring that grant
- **THEN** access is denied immediately and an expired grant is removed from authorization data

## ADDED Requirements

### Requirement: App CRM entry access is derived from current grants

The App MUST be able to query CRM access for every active business account. The response includes whether access exists, whether it is global, and the currently active customer IDs. No-grant employees receive an empty scope and MUST NOT see the CRM entry; all data APIs still enforce permission independently.

#### Scenario: Show CRM for an active customer grant
- **GIVEN** an employee has at least one active customer grant
- **WHEN** the App reads the CRM access endpoint
- **THEN** it returns CRM access and only the currently active customer IDs

#### Scenario: Hide CRM when no grant is active
- **GIVEN** an employee has no global grant and no active customer grant
- **WHEN** the App reads CRM access
- **THEN** the response reports no access and an empty customer ID list

### Requirement: CRM employee assignment choices follow CRM grant scope

The App MUST use CRM-specific employee candidates for offline-business primary-responsible and participant selectors. Active founders and employees with global CRM access can search and select any active business employee with a valid company supervisor chain. Employees with customer-scoped access can select the founder in addition to their existing role-based assignment range. CRM grants MUST NOT broaden employee choices in task APIs.

#### Scenario: Allow global CRM employees to select company-wide business staff
- **GIVEN** an active employee has a global CRM grant
- **WHEN** they choose a primary responsible person or participant for a CRM offline business
- **THEN** the CRM selector includes eligible active employees from every department and team
- **AND** the task employee selector keeps its existing role-based range

#### Scenario: Keep customer-scoped employee selection unchanged
- **GIVEN** an employee has only customer-scoped CRM access
- **WHEN** they choose employees for a CRM offline business
- **THEN** the CRM selector includes the founder and the existing role-based assignment range

### Requirement: Founders manage employee CRM grants from the App

The founder's “我的” page MUST show “授权客户信息” directly below “标签管理”. Only the founder can list, create and revoke grants. The list shows permanent global grants and non-expired customer grants, including future grants labelled pending; expired customer grants are deleted and not shown.

#### Scenario: Manage the founder's authorization list
- **GIVEN** the founder opens “我的” in the App
- **WHEN** the founder selects “授权客户信息”
- **THEN** the entry is below “标签管理” and the page lists current and future grants with employee and scope details

#### Scenario: Search for an employee and customer when creating a grant
- **GIVEN** the founder opens the new grant form
- **WHEN** the founder selects an employee or customer
- **THEN** employees can be selected from the organization tree or found by name, role, department or team search
- **AND** customers can be found by name, mall username or phone number, and the selected customer remains selected when the search keyword changes

#### Scenario: Grant and revoke global CRM access
- **GIVEN** the founder selects an employee and global scope
- **WHEN** the founder saves or deletes the grant
- **THEN** the employee receives permanent full CRM access or loses that access immediately

### Requirement: Customer-scoped CRM grants have a fixed validity period

A customer grant MUST identify one employee, one customer, a start time and an end time. It is effective in `Asia/Shanghai` during `[starts_at, ends_at)`. At or after the end time the grant cannot authorize a request and MUST be deleted.

#### Scenario: Enforce the customer grant interval
- **GIVEN** a customer grant has configured start and end times
- **WHEN** the employee requests access before the start or at/after the end
- **THEN** the request is denied
- **AND** an expired grant is removed from the authorization list and storage

### Requirement: Scoped write access is limited by record creator

The backend MUST record the authenticated creator for App-created orders, offline businesses and follow-ups. A customer-scoped employee can edit or delete only records they created under a currently granted customer. Missing or different creator identity makes a record read-only to that employee. Global CRM access retains full edit and delete capability.

#### Scenario: Reject changes to records with no matching creator
- **GIVEN** a customer-scoped employee views an existing record whose creator is another employee or unknown
- **WHEN** the employee attempts to edit or delete the record
- **THEN** the backend rejects the operation

#### Scenario: Stop own-record writes when customer access expires
- **GIVEN** an employee created an order, business or follow-up under a customer grant
- **WHEN** that grant expires or is revoked
- **THEN** the employee can no longer edit or delete the record through that grant

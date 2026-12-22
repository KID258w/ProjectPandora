# Spec Delta

## Purpose

Define the company-internal CRM customer, online order, and offline business workflows for the Web administration console and Android app.

## ADDED Requirements

### Requirement: CRM customer profiles unify mall membership data and orders

The system MUST represent mall customers separately from employee accounts, keyed by the assumed unique mall `用户名称`. It MUST store the imported membership fields and display real name when present, otherwise mall username. Customer lists MUST provide the agreed search, filters, and real-name-first ordering. Membership is active through its expiry date, inclusive, in `Asia/Shanghai`.

#### Scenario: List customers in display order

- **GIVEN** the CRM contains customers with and without a real name
- **WHEN** an authorized user opens the customer list without specifying a sort order
- **THEN** named customers appear before customers without a real name
- **AND** each row uses the real name if present, otherwise the mall username

#### Scenario: Search and filter customers

- **GIVEN** the CRM contains customers with different membership and real-name states
- **WHEN** a user searches by real name, mall username, or associated phone number and applies membership or real-name filters
- **THEN** the list contains only matching customers and supports the requested filter combination

#### Scenario: Validate membership for a new offline association

- **GIVEN** a customer has no real name or their membership has expired before today in `Asia/Shanghai`
- **WHEN** an App user attempts to associate that customer with a new offline business
- **THEN** the system rejects the association and explains that an active, real-name membership is required

### Requirement: Web administrators can import mall customers and online orders

The Web CRM MUST accept supported mall Excel workbooks. Each valid row represents an order; match customers by mall username and enforce a global unique order number. Later imports update existing orders, and duplicate numbers within one workbook use the last valid row. Report invalid rows and reject unsupported or unreadable workbooks as a whole.

#### Scenario: Import orders for existing and new customers

- **GIVEN** an administrator uploads a valid export with rows for an existing username and a username not yet in CRM
- **WHEN** the import is processed
- **THEN** existing customers are matched and missing customers are created
- **AND** each valid order is linked to the matching customer
- **AND** the result reports created, updated, skipped, and invalid rows

#### Scenario: Update duplicate orders from a later import

- **GIVEN** an order number already exists in CRM
- **WHEN** a later import contains that order number with updated values
- **THEN** the existing order is updated and no duplicate order is created

#### Scenario: Report row and workbook errors

- **GIVEN** an upload contains rows with missing required values or an unreadable workbook structure
- **WHEN** the administrator imports the file
- **THEN** row errors identify their source row and reason while valid rows are reported as processed
- **AND** an unreadable or unsupported workbook is rejected as a whole

### Requirement: CRM imports preserve membership values and enforce size limits

The importer MUST update existing customer membership fields only from nonblank cells; blank cells preserve prior values and numeric zero is valid. Blank fields on new customers remain empty. Reject a workbook before writes if it exceeds 50,000 nonblank rows or the configured file limit, which defaults to 100 MiB.

#### Scenario: Preserve blank membership cells during import

- **GIVEN** an existing customer has membership profile values and a later import has blank cells for some of those fields
- **WHEN** the import is processed
- **THEN** the existing values for blank fields remain unchanged
- **AND** nonblank fields are updated, including numeric zero

#### Scenario: Reject an import that exceeds the workbook limits

- **GIVEN** an administrator uploads a workbook larger than the configured file limit or with more than 50,000 nonblank data rows
- **WHEN** the import is processed
- **THEN** the whole import is rejected before any customer or order is written

### Requirement: Authorized users can view and maintain online orders

Web customer details MUST show the imported mall profile and associated online orders, with the agreed order search and filters. Web administrators can maintain customers and orders under existing Web rules. The App MUST let a founder create one order from a customer profile, associate it to that customer, and reject a duplicate order number. Founders MUST also be able to edit and permanently delete an order from its detail view; other App accounts MUST not see these controls, and server-side writes MUST enforce founder authorization.

#### Scenario: Filter an online order list

- **GIVEN** a customer has orders with different products, transaction numbers, states, amounts, and order times
- **WHEN** an authorized user searches by order number, goods information, or transaction number and filters by order state, payment state, amount range, or order-time range
- **THEN** the list returns orders matching all supplied search and filter criteria

#### Scenario: Display detailed statuses while keeping coarse filters

- **GIVEN** orders have detailed source values such as `已完成`, `已退款`, `售后中`, or `已关闭`
- **WHEN** an authorized user views the order list or filters by `正常/其它状态` and `已支付/未支付`
- **THEN** each order displays its detailed source status and payment status unchanged
- **AND** the order filter puts every status outside the normal allowlist, including unmapped values, in `其它状态`
- **AND** the payment filter remains `已支付/未支付`

#### Scenario: Create one online order from an App customer profile

- **GIVEN** a founder opens an existing customer profile in the App
- **WHEN** the founder submits a valid online order
- **THEN** the order is associated with that customer without asking for the customer or membership fields again
- **AND** the customer's online order list is refreshed

#### Scenario: Reject a duplicate manually entered order number

- **GIVEN** an online order number already exists
- **WHEN** a founder attempts to create another order with that number in the App
- **THEN** the system rejects the request and identifies the existing-order conflict

#### Scenario: Edit an online order from an App customer profile

- **GIVEN** a founder opens an existing online order from a customer profile
- **WHEN** the founder edits and saves its order fields
- **THEN** the order is updated without changing its associated customer
- **AND** the customer's online order list is refreshed
- **AND** an empty optional text field can clear the stored value

#### Scenario: Delete an online order from an App customer profile

- **GIVEN** a founder opens an existing online order
- **WHEN** the founder confirms deletion
- **THEN** the order is permanently deleted and the customer's online order list is refreshed
- **AND** non-founder App accounts do not see edit or delete controls and cannot call the write endpoints successfully

### Requirement: App users can record a shared offline business for multiple customers

The App MUST provide `客户与业务` lists and a shared offline-business form. A profile entry is locked to that customer; a business-list entry allows searchable selection of multiple existing customers without membership restrictions. The system MUST persist an immutable entry source (`customer_profile` or `business_list`). Customer-profile-origin businesses MUST remain linked to their original single customer and MUST reject adding or removing customer links. Business-list-origin businesses MUST allow founders to add or remove customer links while editing the business. One record MUST contain shared business fields and one quantity, amount, and note detail per customer. The main-responsible and participant selectors MUST show employee positions and present candidates in an expandable department/team/staff tree, like the founder task-assignee picker, with search by name or position. Amount allows zero. App customer creation, existing-business linking, and payment status are out of scope.

#### Scenario: Enter a single-customer business from a profile

- **GIVEN** a founder opens an eligible customer profile
- **WHEN** the founder records an offline business from that profile
- **THEN** the customer is preselected and locked
- **AND** exactly one customer detail is saved with the shared business
- **AND** the business stores the immutable `customer_profile` entry source

#### Scenario: Keep the customer fixed for a profile-origin business

- **GIVEN** a business was created from a customer profile
- **WHEN** a founder later edits the business or directly calls a customer-link endpoint
- **THEN** the original customer association can be retained and its detail fields can be edited
- **AND** attempts to add or remove a customer association are rejected

#### Scenario: Enter a multi-customer business from the business list

- **GIVEN** a founder opens the App business list
- **WHEN** the founder searches for and selects multiple eligible customers, enters shared business fields and each customer's detail, then saves
- **THEN** the system creates one shared business record and a separate detail for each selected customer
- **AND** the business appears in the business list and every associated customer profile
- **AND** the business stores the immutable `business_list` entry source

#### Scenario: Change customers on a business-list-origin business

- **GIVEN** a business was created from the business list
- **WHEN** a founder edits its customer detail collection
- **THEN** customers can be added or removed while at least one association remains
- **AND** remaining customer details are preserved

### Requirement: Offline business edits and deletion preserve the selected impact scope

App mutations MUST preserve whether an operation applies to one customer relationship or the whole shared business. Removing a customer relationship MUST NOT affect other customers; an orphan business MUST be deleted. Whole-business deletion MUST show the affected customer count. Deleting a customer removes its profile, orders, and business links while retaining shared businesses still linked to others.

#### Scenario: Edit a customer-specific detail

- **GIVEN** an offline business is associated with multiple customers
- **WHEN** an authorized user edits the business from one customer's profile
- **THEN** only that customer's quantity/headcount, amount, or note changes
- **AND** the shared business and all other customer details remain unchanged

#### Scenario: Remove one customer from a shared business

- **GIVEN** an offline business still has other customer associations
- **WHEN** an authorized user removes it from one customer profile
- **THEN** only that customer's association and detail are deleted
- **AND** the business remains visible to the other associated customers

#### Scenario: Delete a single-customer business from its profile

- **GIVEN** an offline business has exactly one associated customer
- **WHEN** an authorized user deletes the business from that customer's profile
- **THEN** the system deletes the whole business and its customer detail

#### Scenario: Delete a whole shared business

- **GIVEN** an offline business is associated with multiple customers
- **WHEN** an authorized user confirms whole-business deletion from the business list
- **THEN** the system removes the business and all its customer details
- **AND** the confirmation identifies the number of affected customers

#### Scenario: Delete a customer while retaining a shared business for others

- **GIVEN** a customer with orders is linked to an offline business also linked to other customers
- **WHEN** an authorized user deletes the customer
- **THEN** the customer's profile, online orders, and business link are deleted
- **AND** the shared business and other customers' details remain

### Requirement: CRM write permissions follow each client's existing authorization boundary

Web CRM endpoints MUST use the existing Web administrator authentication, authorization, and audit rules and MUST NOT add an App founder-role check. App CRM customer, online-order, offline-business, and follow-up reads and mutations MUST require an active founder business account. Other accounts MUST not see the CRM entry, and the backend MUST reject every App CRM request from them.

#### Scenario: Use existing Web administrator authorization

- **GIVEN** a Web account is authenticated and authorized under the existing administrator rules
- **WHEN** it reads or writes CRM data through the Web administration console
- **THEN** the CRM operation follows those existing administrator permissions and audit behavior

#### Scenario: Allow active founders to use App CRM

- **GIVEN** an active founder business account uses the App CRM
- **WHEN** it queries or creates, edits, or deletes a CRM record
- **THEN** the client exposes the CRM entry and the backend allows the request

#### Scenario: Deny all App CRM access to non-founders

- **GIVEN** a non-founder business account uses the App
- **WHEN** it views the company work screen or directly requests any App CRM endpoint
- **THEN** it does not see the CRM entry and the backend rejects all CRM requests with `403`

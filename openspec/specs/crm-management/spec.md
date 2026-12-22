## Purpose

Define company-internal CRM customer profiles, mall orders, offline businesses, and customer follow-up workflows for the Web administration console and Android app.

## Requirements

### Requirement: CRM customer profiles unify mall membership data and orders

The system MUST represent CRM customers separately from employee accounts and support `mall_import` and `app_manual` profile sources. App-manual profiles require a customer name or form of address; phone and note are optional. Mall username and membership data MAY be absent for App-manual profiles. Membership is not required for offline-business association.

#### Scenario: List customers in display order

- **GIVEN** the CRM contains customers with and without a real name
- **WHEN** an authorized user opens the customer list without specifying a sort order
- **THEN** named customers appear before customers without a real name
- **AND** each row uses the best available customer label, preferring the real name when present

#### Scenario: Search and filter customers

- **GIVEN** the CRM contains customers with different sources and membership states
- **WHEN** a user searches by available customer identity and applies supported membership or real-name filters
- **THEN** the list contains only matching customers and supports the requested filter combination

#### Scenario: Include named App-manual profiles in the App name filter

- **GIVEN** an App-manual profile has its required display name and a mall profile has no real name
- **WHEN** an App user selects the “verified/name recorded” filter
- **THEN** the list includes the App-manual profile and any mall profiles with real names
- **AND** selecting “unverified” includes mall profiles without real names
- **AND** the App-manual name is treated as recorded profile information, not proof of mall identity verification

#### Scenario: Create a customer without mall membership

- **WHEN** a founder creates an App-manual customer with a name or form of address and optional phone and note
- **THEN** the CRM stores the profile for App business records
- **AND** no mall username or membership is required

#### Scenario: Import a mall account separately from an App profile

- **GIVEN** an App-manual profile exists without a mall username
- **WHEN** a mall Excel import contains the same person under a mall username
- **THEN** the importer creates a separate mall-imported profile and does not link or merge the records
- **AND** App keeps the two profiles as separate customer entries

### Requirement: Web administrators can import mall customers and online orders

The Web CRM MUST accept supported mall Excel workbooks. Each valid row represents an order; match mall-imported customers by mall username and enforce a global unique order number. Later imports update existing orders, and duplicate numbers within one workbook use the last valid row. Report invalid rows and reject unsupported or unreadable workbooks as a whole.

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

### Requirement: Web CRM shows mall-imported data only

Web customer and order queries MUST return mall Excel-imported customers and orders only. App-manual customer profiles and their App-manual orders MUST remain outside the Web CRM dataset.

#### Scenario: Keep App-manual records out of Web CRM

- **WHEN** Web lists customers and online orders
- **THEN** it does not return App-manual profiles or App-manual orders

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

Web customer details MUST show the imported mall profile and Excel orders. Administrators maintain Web-visible records under existing rules. In App, founders can create one order per profile, reject duplicates, edit, or permanently delete; other accounts see no write controls and backend writes require founder authorization.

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

The App MUST provide `客户与业务` and a shared offline-business form. A profile entry is locked to that customer; a business-list entry searches and selects multiple existing customers without source or membership restrictions. The system MUST persist an immutable entry source (`customer_profile` or `business_list`). Customer-profile-origin businesses MUST remain linked to their original single customer and MUST reject adding or removing customer links. Business-list-origin businesses MUST allow founders to add or remove customer links while editing the business. Each record stores shared business and employee fields plus per-customer quantity, amount, and note. Employee selectors use an expandable organization tree and support name or position search. Amount allows zero. Existing-business linking and payment status are out of scope.

#### Scenario: Enter a single-customer business from a profile

- **GIVEN** a founder opens an existing customer profile without mall membership
- **WHEN** the founder records an offline business from that profile
- **THEN** the customer is preselected and locked
- **AND** exactly one customer detail is saved with the shared business without a membership check
- **AND** the business stores the immutable `customer_profile` entry source

#### Scenario: Keep the customer fixed for a profile-origin business

- **GIVEN** a business was created from a customer profile
- **WHEN** a founder later edits the business or directly calls a customer-link endpoint
- **THEN** the original customer association can be retained and its detail fields can be edited
- **AND** attempts to add or remove a customer association are rejected

#### Scenario: Enter a multi-customer business from the business list

- **GIVEN** a founder opens the App business list
- **WHEN** the founder searches for and selects multiple existing customers, including one without a mall account, enters shared business fields and each customer's detail, then saves
- **THEN** the system creates one shared business record and a separate detail for each selected customer
- **AND** the business appears in the business list and every associated customer profile
- **AND** the business stores the immutable `business_list` entry source

#### Scenario: Change customers on a business-list-origin business

- **GIVEN** a business was created from the business list
- **WHEN** a founder edits its customer detail collection
- **THEN** customers can be added or removed while at least one association remains
- **AND** remaining customer details are preserved

#### Scenario: Associate an App-only customer with offline business

- **GIVEN** a customer has no mall username or membership profile
- **WHEN** a founder selects that customer for a new offline business
- **THEN** the customer can be associated without a membership eligibility check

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

### Requirement: App users can create customer follow-up records

Each App customer profile MUST show follow-up records and a create action beside customer business creation. A follow-up stores a title, time, body, optional free-text association note, and the authenticated creator. Only founders may create, edit, or delete follow-ups. Editing MUST preserve the original creator. App deletion requires confirmation and permanently deletes only that follow-up. Customer deletion cascades to its follow-ups.

#### Scenario: Create a customer follow-up

- **WHEN** a founder submits a title, follow-up time, body, and optional association note from a customer profile
- **THEN** the record is linked to that customer and the authenticated employee is stored as the follow-up employee
- **AND** the association note is stored as free text without an offline-business relation

#### Scenario: Edit a customer follow-up

- **GIVEN** a founder opens an existing follow-up record
- **WHEN** the founder updates and saves its title, follow-up time, body, or association note
- **THEN** the follow-up is updated and remains attached to the same customer
- **AND** the employee shown as the follow-up creator remains the original creator

#### Scenario: Delete a customer follow-up

- **GIVEN** a founder selects delete on a follow-up record
- **WHEN** the founder confirms the deletion
- **THEN** that follow-up is permanently deleted and removed from the customer profile
- **AND** other follow-ups and customer records remain unchanged

### Requirement: App founders can edit customer profiles

The App MUST allow founders to edit customer profile fields by source. App-manual profiles allow editing the display name, phone, and note. Mall-imported profiles allow editing the real name and membership fields. The customer source and mall username MUST remain immutable.

#### Scenario: Edit an App-manual customer profile

- **GIVEN** a founder opens an App-manual customer profile
- **WHEN** the founder edits and saves the profile
- **THEN** the display name, phone, and note can be changed without changing the customer source

#### Scenario: Edit a mall-imported customer profile

- **GIVEN** a founder opens a mall-imported customer profile
- **WHEN** the founder edits and saves the real name or membership fields
- **THEN** the profile fields are updated while the mall username and source remain unchanged
- **AND** a later Excel import overwrites nonblank mall fields and preserves existing values for blank cells

### Requirement: App-manual customers can have App-only online orders

The App MUST allow a founder to create and view one-at-a-time online orders under an App-manual customer profile. These orders MUST be marked as App-origin data and MUST remain outside Web CRM customer and order queries.

#### Scenario: Record an order under an App-manual customer

- **GIVEN** a customer profile was created manually in the App and has no mall username
- **WHEN** a founder enters an online order from that profile
- **THEN** the order is associated with that profile and appears in its App order list
- **AND** Web CRM does not return the App-origin order

### Requirement: App founders can delete customer profiles beside profile editing

The App MUST provide a delete action beside customer profile editing for both `mall_import` and `app_manual` profiles. The action MUST require confirmation and explain that the profile, all associated online orders, follow-up records, and the customer's offline-business links will be permanently deleted. Shared businesses linked to other customers MUST remain; orphaned businesses and participant links MUST be cleaned up.

#### Scenario: Delete a customer of either source from the App

- **GIVEN** a founder opens a customer profile created by Web import or App entry
- **WHEN** the founder confirms permanent deletion from the customer profile
- **THEN** the customer, its orders, follow-ups, and offline-business links are deleted
- **AND** shared businesses with other customers remain while orphaned businesses are removed
- **AND** non-founder accounts cannot delete the customer

### Requirement: CRM write permissions follow each client's existing authorization boundary

Web CRM MUST follow existing administrator authentication, authorization, and audit rules. App CRM customer, online-order, offline-business, and follow-up reads and mutations MUST require an active founder business account. Other accounts MUST not see the CRM entry, and the backend MUST reject every App CRM request from them.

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

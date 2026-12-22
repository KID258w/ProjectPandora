## MODIFIED Requirements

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

- **WHEN** a founder associates an App-only customer with a single- or multi-customer offline business
- **THEN** the business and customer detail are saved without a mall-account or membership check

## ADDED Requirements

### Requirement: Web CRM shows mall-imported data only

Web customer and order queries MUST return mall Excel-imported customers and orders only. App-manual customer profiles and their App-manual orders MUST remain outside the Web CRM dataset.

#### Scenario: Keep App-manual records out of Web CRM

- **WHEN** Web lists customers and online orders
- **THEN** it does not return App-manual profiles or App-manual orders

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

#### Scenario: Keep an Excel import from replacing an App-manual order

- **GIVEN** an App-manual order already uses a globally unique order number
- **WHEN** a mall Excel import contains the same order number
- **THEN** that import row reports an order-number conflict and is skipped
- **AND** the existing order and customer association remain unchanged

### Requirement: App founders can delete customer profiles beside profile editing

The App MUST provide a delete action beside customer profile editing for both `mall_import` and `app_manual` profiles. The action MUST require confirmation and explain that the profile, all associated online orders, follow-up records, and the customer's offline-business links will be permanently deleted. Shared businesses linked to other customers MUST remain; orphaned businesses and participant links MUST be cleaned up.

#### Scenario: Delete a customer of either source from the App

- **GIVEN** a founder opens a customer profile created by Web import or App entry
- **WHEN** the founder confirms permanent deletion from the customer profile
- **THEN** the customer, its orders, follow-ups, and offline-business links are deleted
- **AND** shared businesses with other customers remain while orphaned businesses are removed
- **AND** non-founder accounts cannot delete the customer

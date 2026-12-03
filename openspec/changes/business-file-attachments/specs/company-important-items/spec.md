## MODIFIED Requirements

### Requirement: Published items are common and limited on mobile
The system SHALL return the same published items to all authenticated mobile business users, in administrator order and capped at ten. Home SHALL preview the first five and link to the list. Each list item SHALL expand inline to show its full body followed by its attachments, with one row per file, a file-type icon, name, and download action. The mobile flow SHALL NOT open a separate item detail screen. Draft and offline items and their attachments SHALL NOT be returned.

#### Scenario: Mobile user views published items
- **WHEN** any authenticated mobile business user opens the Home company-important-items card and then selects “View all”
- **THEN** Home previews the first five currently published items, and the secondary list shows up to ten in administrator-defined order; expanding a row reveals its full body and attachments in the same list screen

#### Scenario: User downloads a published item attachment
- **WHEN** an authenticated mobile user expands a published item and selects a listed attachment
- **THEN** the App requests a short-lived download URL from the backend and saves the file locally; the details response itself contains no permanent URL

#### Scenario: Draft or offline item is requested
- **WHEN** a mobile user requests an unpublished or offline item or its attachment
- **THEN** the system returns no content, attachment metadata, or download URL

#### Scenario: Administrator reaches the published-item limit
- **WHEN** ten items are already published and an administrator attempts to publish another
- **THEN** the system rejects publication and requires an existing item to be unpublished first

#### Scenario: Administrator unpublishes an item
- **WHEN** an administrator unpublishes a published item
- **THEN** it disappears from mobile results while its record and audit history remain available in administration

## ADDED Requirements

### Requirement: Administrators manage company-item attachments in Web
The Web create/edit form SHALL let an authenticated administrator optionally upload multiple files to a company item, list its associated files, and remove them. Upload bytes SHALL go directly from the browser to private COS using backend-issued authorization.

#### Scenario: Administrator adds multiple files to an item
- **WHEN** an administrator selects multiple allowed files while creating or editing an item and saves
- **THEN** each verified upload is linked to that item and appears in the Web attachment list; if the item is published, App users can see the files under the item

#### Scenario: Administrator removes an item attachment
- **WHEN** an administrator removes a listed attachment and saves the item
- **THEN** the file is no longer visible or downloadable for that item and COS deletion is queued

#### Scenario: Administrator downloads an item attachment
- **WHEN** an administrator with access to the company-item editor requests one of its files, including from a draft or offline item
- **THEN** the backend authorizes the administrative download and returns a short-lived URL

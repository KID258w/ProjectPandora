# Spec Delta

## Purpose

为 Web 管理员提供按员工维护的劳动合同电子档案，跟踪合同有效期和续签历史，并通过授权访问合同文件。

## ADDED Requirements

### Requirement: Web administrators can open an employee contract archive
The system MUST allow every authenticated Web administrator to open and manage a contract archive for an existing business employee. Contract records MUST remain separate from employee account fields, although an initial contract may be created in the same employee registration flow. The archive MUST NOT be exposed through Android APIs.

#### Scenario: Open an employee archive with no contract records
- **WHEN** an administrator selects the employee row's 「合同」 action
- **THEN** the Web console opens that employee's archive in a right-side drawer and shows 「未签订」 with a contract registration action

#### Scenario: Restrict contract archives to Web administrators
- **WHEN** an unauthenticated request or Android business account requests contract data or a contract file URL
- **THEN** the backend rejects the request without returning contract data or a COS address

### Requirement: Employee creation may optionally include an initial contract
The Web employee creation form MUST allow an administrator to create a business account with or without an initial contract. Omitting a contract MUST preserve the existing employee creation flow. When an initial contract is included, the system MUST save the employee account, contract record, file associations, and corresponding audit entries as one database transaction after all required uploads are verified.

#### Scenario: Create an employee without a contract
- **WHEN** an administrator submits a valid employee form without contract files or contract dates
- **THEN** the system creates the employee account using the existing flow and the employee archive has no contract record

#### Scenario: Create an employee with an initial contract
- **WHEN** an administrator submits a valid employee form with required contract dates and completed, verified main and optional supplemental files
- **THEN** the system creates the employee account, initial contract, file associations, and audit entries together

#### Scenario: Reject an invalid initial contract without a partial account
- **WHEN** an initial contract fails required-field, file-association, or COS verification checks
- **THEN** the system does not create a partial employee account or usable contract record and reports an error that allows correction or retry

### Requirement: Main contract files provide best-effort OCR assistance
After a main contract file is selected or replaced, the Web workflow MUST attempt to recognize the employee name, national ID number, phone number, signed date, start date, and end date. Recognized fields MUST be filled into the relevant form and remain editable. Missing fields MUST remain available for manual entry; OCR failure or inaccurate recognition MUST NOT block saving valid user-entered data. Supplemental files MUST NOT trigger contract OCR.

#### Scenario: Fill recognized values during employee creation
- **WHEN** OCR recognizes one or more employee fields or contract dates for the selected main contract
- **THEN** the employee and contract form fields are populated with those values and the administrator can edit them before submission

#### Scenario: Continue when OCR misses fields or fails
- **WHEN** OCR does not recognize a field or the OCR service is unavailable
- **THEN** the administrator can manually enter or correct required values and continue without an OCR success requirement

#### Scenario: Warn when an existing employee's identity differs
- **WHEN** OCR on a new main contract for an existing employee detects a different name, national ID number, or phone number
- **THEN** the Web interface shows a non-blocking warning identifying the mismatched field names and MUST NOT modify the employee profile

### Requirement: Supported files can be previewed before final submission
The Web forms for employee creation, contract registration, renewal, and editing MUST allow selected PDF, PNG, and JPEG files to be previewed before the final submission. Other permitted file types MUST show their file metadata and remain downloadable after they are archived. Pre-submit previews MUST use the selected local file and MUST NOT expose a public or persistent COS URL.

#### Scenario: Preview a supported file before saving
- **WHEN** an administrator selects a PDF, PNG, or JPEG contract file in one of the supported forms
- **THEN** the administrator can open and close an inline preview before saving the employee or contract

#### Scenario: Show metadata for a file without inline preview
- **WHEN** an administrator selects an allowed TXT, DOC, DOCX, XLS, or XLSX file
- **THEN** the form displays its filename and size, and the file is available for download after successful archival

### Requirement: Contract records preserve signed documents and renewal history
Each contract record MUST contain its employee, signed date, start date, end date, one required main contract file, and zero or more supplemental files. A renewal MUST create a new record and MUST preserve earlier contract records and their files. The archive MUST show the current contract first, pending renewals next, then historical records in descending signed-date order.

#### Scenario: Register a signed contract
- **WHEN** an administrator submits valid dates and a completed, verified main contract file with optional supplemental files
- **THEN** the system saves a new contract record and its file associations

#### Scenario: Reject an invalid contract record
- **WHEN** the start date is later than the end date, the main file is missing, or an upload is incomplete or fails COS verification
- **THEN** the system rejects the save and does not create a usable contract record

#### Scenario: Register a renewal before the current contract expires
- **WHEN** an administrator registers a signed future renewal while the current contract remains effective
- **THEN** the system preserves both records and displays the renewal as pending effectiveness without replacing the current contract

#### Scenario: Display the contract timeline
- **WHEN** an employee has a current contract, a pending renewal, and historical contracts
- **THEN** the archive displays them in that order and sorts historical records by signed date from newest to oldest

### Requirement: Contract uploads enforce file limits and provide clear feedback
The system MUST allow at most 10 files per contract record, including the main contract, with each file no larger than 10 MiB and using the existing COS attachment allowlist. The upload UI MUST omit a percentage progress bar and MUST provide an error and retry action when upload or COS verification fails.

#### Scenario: Reject too many, too large, or unsupported files
- **WHEN** an administrator selects more than 10 total files, a file larger than 10 MiB, or a file outside PDF, PNG, JPEG, TXT, DOC, DOCX, XLS, or XLSX
- **THEN** the Web UI prevents adding it and the backend rejects any request that bypasses the UI validation

#### Scenario: Show upload completion and failure
- **WHEN** a file upload succeeds or fails
- **THEN** the UI shows the archived file after success or a readable error with a retry action after failure, and never displays a percentage progress bar

### Requirement: Contract status follows effective dates
The system MUST derive contract status from the employee's contract records and their effective dates using the `Asia/Shanghai` natural date. It MUST show 「未签订」 when there is no contract record, 「有合同」 when a contract is effective, and 「已失效」 when contract history exists but no contract is currently effective.

#### Scenario: Keep the current contract effective through its end date
- **WHEN** the current contract's end date is today
- **THEN** the employee status remains 「有合同」

#### Scenario: Switch to a renewal on its start date
- **WHEN** the current contract has ended and a registered renewal reaches its start date
- **THEN** the renewal becomes the current contract and the archive status is recalculated from its effective dates

#### Scenario: Show expired status during a gap between contracts
- **WHEN** an employee has contract history but no contract is effective today
- **THEN** the archive shows 「已失效」 until a subsequent contract becomes effective

### Requirement: The employee list indicates contracts nearing expiry
The system MUST show a red dot on the employee row's 「合同」 action when the current contract ends within 14 natural days, including the end date, unless a successor renewal has already been registered. The red dot MUST NOT create a separate contract status.

#### Scenario: Remind when no renewal is recorded
- **WHEN** the current contract ends within 14 natural days and no successor renewal is registered
- **THEN** the employee row's 「合同」 action shows a red dot while the status remains 「有合同」

#### Scenario: Suppress the reminder after renewal registration
- **WHEN** a successor renewal is registered before the current contract ends
- **THEN** the current contract's 「合同」 action no longer shows the expiry red dot

#### Scenario: Do not remind for unsigned, expired, or distant contracts
- **WHEN** no contract exists, no contract is effective today, or the current contract ends more than 14 natural days from today
- **THEN** the employee row's 「合同」 action does not show an expiry red dot

### Requirement: Administrators can edit contract records without deleting history
The system MUST allow administrators to edit current or historical contract dates and file associations, while keeping the employee association read-only. It MUST NOT provide a contract-record delete operation. Replacing or removing a file MUST first save the validated association change and then delete the prior COS object; failed upload or validation MUST preserve the existing file.

#### Scenario: Replace a contract file
- **WHEN** an administrator replaces a main file with a successfully uploaded and verified file
- **THEN** the system associates the new file, removes the prior file association, and deletes the prior COS object without retaining a file version

#### Scenario: Preserve the old file when replacement fails
- **WHEN** the new file upload or COS validation fails
- **THEN** the system keeps the existing file association and reports an error with a retry action

#### Scenario: Remove a supplemental file
- **WHEN** an administrator removes a supplemental file and saves the record successfully
- **THEN** the system removes its association and deletes the corresponding COS object

#### Scenario: Correct a historical contract
- **WHEN** an administrator edits a historical contract's dates or files
- **THEN** the system updates that record, retains the contract record, and recalculates the employee status and expiry reminder

### Requirement: Contract files are private and accessed through authorized URLs
The system MUST keep contract files private in COS and MUST recheck Web administrator authorization and contract-file association before issuing a short-lived URL. PDF, PNG, and JPEG files MUST support inline preview; other allowed formats MUST be offered as downloads.

#### Scenario: Preview a supported contract file
- **WHEN** an authorized administrator requests preview for a PDF or image linked to the employee's contract
- **THEN** the system issues a short-lived inline URL for that file

#### Scenario: Deny an unlinked or unauthorized file request
- **WHEN** a request is made without administrator authorization or the file is not linked to the requested contract
- **THEN** the system rejects it and returns no COS URL

### Requirement: Contract operations are auditable without retaining file contents
The system MUST record successful contract registration, renewal, and edits in the administrator operation log, including the administrator, employee, operation type, and changed contract metadata. The log MUST NOT contain contract contents, COS credentials, or signed temporary URLs.

#### Scenario: Record a contract edit
- **WHEN** an administrator successfully changes a contract's dates or file associations
- **THEN** the operation log records the before-and-after metadata without storing the file contents or access URL

#### Scenario: Audit an initial contract created with an employee
- **WHEN** an administrator creates an employee account with an initial contract
- **THEN** the employee creation and contract registration are audited without storing OCR source text, full identity numbers, file contents, or signed URLs

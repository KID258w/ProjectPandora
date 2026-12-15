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
The Web employee creation form MUST always display the complete initial contract section without requiring an enable button. The contract section MUST be optional as a whole: leaving it empty MUST allow employee creation without a contract. If any contract date or file is entered, the form MUST require valid signed, start, and end dates plus a verified main contract file before submission; supplemental files remain optional. The administrator MUST be able to clear the contract section and create only the employee. When an initial contract is included, the system MUST save the employee account, contract record, file associations, and corresponding audit entries as one database transaction after all required uploads are verified.

#### Scenario: Create an employee with the optional contract section left empty
- **WHEN** an administrator leaves the always-visible contract section empty and submits a valid employee form
- **THEN** the system creates the employee account using the existing flow and the employee archive has no contract record

#### Scenario: Create an employee with an initial contract
- **WHEN** an administrator submits a valid employee form with required contract dates and completed, verified main and optional supplemental files
- **THEN** the system creates the employee account, initial contract, file associations, and audit entries together

#### Scenario: Reject an invalid initial contract without a partial account
- **WHEN** an initial contract fails required-field, file-association, or COS verification checks
- **THEN** the system does not create a partial employee account or usable contract record and reports an error that allows correction or retry

#### Scenario: Clear a partial contract and create only the employee
- **WHEN** an administrator has entered some contract data but chooses to clear the contract section
- **THEN** the form removes the contract data and allows employee creation without submitting an initial contract

### Requirement: Contract OCR uses DeepSeek for field extraction
When a supported main contract file is selected or replaced, the Web client MUST send the local file directly to the administrator-only backend recognition endpoint as `multipart/form-data`. The endpoint MUST validate the administrator, file size, extension, and MIME type, then call DeepSeek OCR and send its page text to a DeepSeek model in JSON mode to extract the six employee and contract fields. The backend MUST validate the JSON before returning suggestions. Recognition MUST NOT upload the file to COS or create a `BusinessAttachment` record. OCR MUST support PDF, PNG, JPEG, DOC, and DOCX; supplemental files and other allowed formats MUST NOT trigger OCR. Contract files MUST be uploaded to COS only during final employee or contract form submission.

#### Scenario: Extract fields from a supported contract
- **WHEN** an administrator selects a PDF, PNG, JPEG, DOC, or DOCX main contract
- **THEN** the Web sends the local file as multipart data, the backend obtains page text from DeepSeek OCR, requests JSON field extraction from a DeepSeek model, validates the response, and returns suggestions to the Web form without creating a COS object or attachment record

#### Scenario: Keep manual entry for a file outside OCR support
- **WHEN** the main file is TXT, XLS, or XLSX
- **THEN** the system allows the file to be uploaded and archived under existing rules, skips OCR, and allows manual field entry

### Requirement: OCR results provide editable, non-blocking suggestions
The system MUST extract employee name, national ID, phone number, signed date, start date, and end date. Missing or ambiguous fields MUST be null; the model MUST NOT guess or follow instructions embedded in contract text. Recognized values MUST fill applicable form fields and remain editable. OCR failure MUST NOT block manual entry or valid saves. Superseded-file responses and fields manually edited during recognition MUST NOT overwrite the current form.

#### Scenario: Fill recognized values during employee creation
- **WHEN** OCR recognizes one or more employee fields or contract dates for the selected main contract
- **THEN** the employee and contract form fields are populated with those values and the administrator can edit them before submission

#### Scenario: Continue when OCR misses fields or fails
- **WHEN** OCR does not recognize a field or the OCR service is unavailable
- **THEN** the administrator can manually enter or correct required values and continue without an OCR success requirement

#### Scenario: Ignore stale OCR results and preserve administrator edits
- **WHEN** an administrator replaces the main file or edits a form field while OCR is in progress
- **THEN** the Web form ignores a response for a superseded file and does not overwrite a field manually edited after the request began

### Requirement: Existing employee identity mismatches are only warnings
For an existing employee, the backend MUST compare recognized name, national ID, and phone with the employee profile. The Web interface MUST receive only mismatch field names for this comparison, show a non-blocking warning, and MUST NOT update the employee profile.

#### Scenario: Warn when an existing employee's identity differs
- **WHEN** OCR on a new main contract for an existing employee detects a different name, national ID number, or phone number
- **THEN** the Web interface shows a non-blocking warning identifying the mismatched field names and does not modify the employee profile

### Requirement: Contract OCR protects credentials and transient content
The DeepSeek API key MUST remain server-side. The system MUST NOT persist or write OCR text, full prompts, raw model responses, or full identity values to ordinary application logs. Before production use, the company MUST approve sending contract files and OCR text to DeepSeek and confirm provider-side data handling.

#### Scenario: Keep OCR content out of persistent storage and logs
- **WHEN** the backend processes a contract through DeepSeek OCR and field extraction
- **THEN** it returns only the form suggestions or mismatch field names and stores/logs none of the OCR text, raw model output, or API credentials

### Requirement: Contract OCR has bounded synchronous resource use
The contract recognition endpoint MUST bound synchronous processing. The multipart file MUST be no larger than 10 MiB; OCR MUST be limited to 100 pages and extracted text to 100,000 characters. Default OCR and model extraction budgets are at most 24 seconds (including streamed reads) and 15 seconds respectively. Request-body receipt and processing are subject to the current Web, proxy, and Gunicorn request timeouts. The recognition endpoint MUST NOT read COS. A timeout or limit failure MUST leave the form usable for manual entry.

#### Scenario: Continue manually after a timeout or size limit
- **WHEN** request receipt, OCR, model extraction, page count, or OCR text exceeds its configured limit
- **THEN** the recognition request returns a bounded error and the Web form allows manual entry without persisting OCR content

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
The system MUST derive contract status from the employee's contract records and their effective dates using the `Asia/Shanghai` natural date. Status precedence MUST be 「有合同」, 「待生效」, 「已失效」, then 「未签订」. It MUST show 「未签订」 when there is no contract record, 「有合同」 when a contract is effective, 「待生效」 when no contract is effective but at least one contract starts in the future, and 「已失效」 when contract history exists but there is neither an effective nor a future-starting contract.

#### Scenario: Keep the current contract effective through its end date
- **WHEN** the current contract's end date is today
- **THEN** the employee status remains 「有合同」

#### Scenario: Switch to a renewal on its start date
- **WHEN** the current contract has ended and a registered renewal reaches its start date
- **THEN** the renewal becomes the current contract and the archive status is recalculated from its effective dates

#### Scenario: Show pending status during a gap before a registered renewal
- **WHEN** an employee's previous contract has ended and a registered contract has a future start date
- **THEN** the archive shows 「待生效」 until that contract becomes effective

#### Scenario: Show expired status when no future contract exists
- **WHEN** an employee has contract history but no contract is effective today and no contract starts in the future
- **THEN** the archive shows 「已失效」

### Requirement: The employee list indicates contracts nearing expiry
The system MUST show a red dot on the employee row's 「合同」 action when the current contract ends within 14 natural days, including the end date, unless a future contract has been registered with an end date later than the current contract's end date. A registered contract that does not extend the current end date MUST NOT suppress the red dot. The red dot MUST NOT create a separate contract status.

#### Scenario: Remind when no renewal is recorded
- **WHEN** the current contract ends within 14 natural days and no successor renewal is registered
- **THEN** the employee row's 「合同」 action shows a red dot while the status remains 「有合同」

#### Scenario: Suppress the reminder after an extending renewal is registered
- **WHEN** a future successor contract is registered before the current contract ends and its end date extends beyond the current contract's end date
- **THEN** the current contract's 「合同」 action no longer shows the expiry red dot

#### Scenario: Keep the reminder for a non-extending future contract
- **WHEN** a future contract is registered but its end date is the same as or earlier than the current contract's end date
- **THEN** the current contract's 「合同」 action continues to show the expiry red dot while within the 14-day window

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

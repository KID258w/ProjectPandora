## ADDED Requirements

### Requirement: File uploads use private COS and short-lived authorization
The system SHALL keep business files in private COS and SHALL issue narrowly scoped, short-lived upload URLs only after backend validation. COS credentials SHALL never be returned to a client.

#### Scenario: Authorized client uploads an allowed file
- **WHEN** an authenticated user requests an upload for a permitted purpose with an allowed file type and size
- **THEN** the backend creates a pending attachment record and returns a signed PUT URL for a server-generated object key; the client uploads the bytes directly to COS

#### Scenario: Client confirms an upload
- **WHEN** the client reports upload completion
- **THEN** the backend verifies the COS object with `HEAD`, checks its size and content type against the request and limits, and marks it ready for association

#### Scenario: Invalid or expired upload is used
- **WHEN** the user is unauthorized, metadata is invalid, the URL has expired, or the uploaded object does not match validated limits
- **THEN** the operation is rejected, no business record is linked, and any rejected object is queued for deletion

### Requirement: Attachment association is scoped to one business object
The system SHALL link only ready attachments uploaded by the current user for the matching purpose, and SHALL prevent an attachment from being linked to a different object or reused by another user.

#### Scenario: A business record is saved with valid attachment IDs
- **WHEN** an authorized parent-record request includes ready, unlinked attachment IDs of the matching purpose
- **THEN** the backend validates the set and links the attachments to that record atomically with its save

#### Scenario: Attachment IDs are invalid or already belong elsewhere
- **WHEN** a request includes another user's, wrong-purpose, incomplete, expired, or differently linked attachment ID
- **THEN** the backend rejects the request without changing the parent record or its existing attachments

#### Scenario: A user cancels an attachment form
- **WHEN** a completed upload remains unlinked for 24 hours
- **THEN** the cleanup process deletes the private COS object and its temporary metadata; linked attachments are not treated as orphans

### Requirement: Attachment limits and file types are enforced by the backend
The system SHALL allow at most 10 files in one attachment group and at most 10 MiB per file. The accepted types SHALL be PDF, PNG, JPEG, TXT, DOC, DOCX, XLS, and XLSX. Client-side validation SHALL NOT replace server validation.

#### Scenario: A parent attachment group exceeds the file-count limit
- **WHEN** a client attempts to save more than 10 attachment IDs for one business parent
- **THEN** the backend rejects the association and identifies the violated limit without linking any new files

#### Scenario: A file exceeds the size limit
- **WHEN** a client requests an upload for a file larger than 10 MiB
- **THEN** the backend rejects the upload-intent request before issuing a signed URL

#### Scenario: A file type is outside the allowlist
- **WHEN** a client requests an executable or otherwise unsupported file type
- **THEN** the backend rejects the request before issuing an upload URL

### Requirement: Downloads require current business authorization
The system SHALL issue a short-lived signed GET URL only after checking access to the attachment's current parent object. API details SHALL return file metadata but SHALL NOT return permanent COS URLs.

#### Scenario: A user downloads an attachment they may view
- **WHEN** an authenticated user requests a linked attachment and passes the existing company-item or task/submission visibility check
- **THEN** the backend returns a short-lived URL that downloads the file as an attachment with its original display filename

#### Scenario: A user cannot view the parent object
- **WHEN** an App user requests an attachment linked to an unpublished item, or any user requests an attachment linked to an inaccessible task/submission
- **THEN** the backend refuses to issue a URL and returns no object key or file bytes

#### Scenario: Parent visibility changes after URL issuance
- **WHEN** an item is unpublished or task visibility changes after a signed URL was issued
- **THEN** no new URL is issued, and any previously issued URL expires within the configured short lifetime

### Requirement: Removed attachments are deleted and cleanup can retry
The system SHALL revoke an attachment's business association before deleting its COS object. A failed object deletion SHALL remain retryable, and cleanup SHALL NOT delete files still linked to a business record.

#### Scenario: An authorized editor removes an attachment
- **WHEN** an administrator or task editor removes an attachment through an authorized parent update
- **THEN** the attachment disappears from that parent immediately and its COS deletion is queued

#### Scenario: COS deletion temporarily fails
- **WHEN** COS rejects or cannot complete an object deletion
- **THEN** the attachment remains marked for deletion and a later cleanup attempt can retry without restoring business visibility

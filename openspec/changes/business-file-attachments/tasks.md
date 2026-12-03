## 1. Backend storage and authorization

- [ ] 1.1 Inspect the existing local company-item attachment rows and `MEDIA_ROOT` files; record a migration, retention, or no-data decision before changing the legacy model.
- [ ] 1.2 Add shared attachment metadata, typed company-item/task/submission associations, status constraints, indexes, and database migrations.
- [ ] 1.3 Add a backend COS client using server-only environment credentials and generate random object keys and method/key-scoped signed PUT/GET URLs.
- [ ] 1.4 Implement upload-intent validation for role, purpose, allowlisted MIME type, and 10 MiB per-file size.
- [ ] 1.5 Implement upload-completion `HEAD` verification, ownership/state checks, atomic attachment-ID association, and the 10-file final-group cap on parent saves.
- [ ] 1.6 Implement download authorization using published company-item visibility and the existing task/submission visibility rules; return metadata without permanent URLs.
- [ ] 1.7 Implement unlink/delete state, COS deletion retries, and cleanup of unlinked objects after 24 hours.
- [ ] 1.8 Update OpenAPI schemas and backend documentation; retire the local multipart endpoint only after the migration decision is resolved.

## 2. Web company-item workflow

- [ ] 2.1 Add multi-file optional upload to the company-item create/edit form using upload intent, direct COS PUT, completion confirmation, and parent association.
- [ ] 2.2 Display associated files in the admin editor and support removing files with backend-mediated cleanup.
- [ ] 2.3 Verify browser CORS, upload retry, filename handling, and signed download behavior against the configured bucket.

## 3. Android workflows

- [ ] 3.1 Display published company-item attachments below the expanded event body, one row per file with type icon, name, and download action.
- [ ] 3.2 Add optional multi-file selection/upload to task create/edit and submit the verified attachment IDs with the task definition.
- [ ] 3.3 Add optional multi-file selection/upload to completion submission and associate files with that `TaskSubmission` version.
- [ ] 3.4 Display task-definition and per-submission attachment groups in role-aware task detail; download through the backend-issued URL and save locally.

## 4. Verification

- [ ] 4.1 Test authorization for admin-only company-item management, published-only App event downloads, task creators/assignees/authorized viewers, and denial for unrelated users or Web task access.
- [ ] 4.2 Test wrong purpose/owner/state, expired URLs, MIME/size/count limits, mismatched COS `HEAD`, duplicate/reused attachment IDs, and atomic parent-save failure.
- [ ] 4.3 Test submission revision preserves each result version's attachments and task-definition attachment edits follow reapproval rules.
- [ ] 4.4 Test unlink deletion, COS deletion retry, and 24-hour unlinked-object cleanup without deleting linked files.
- [ ] 4.5 Run end-to-end browser and Android upload/download checks with private-bucket credentials and verify details never expose permanent COS URLs.

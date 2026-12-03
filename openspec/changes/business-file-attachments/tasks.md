## 1. Backend storage and authorization

- [x] 1.1 Inspect local company-item attachment rows and `MEDIA_ROOT`: the local DB has zero attachment rows and `backend/media/` is absent. Production is unknown, so a retryable legacy-to-COS migration command is included and the deployment guide requires a DB/media backup before migration.
- [x] 1.2 Add shared attachment metadata, typed company-item/task/submission associations, status fields, indexes, and database migrations.
- [x] 1.3 Add a backend COS client using server-only environment credentials and generate random object keys and method/key-scoped signed PUT/GET URLs.
- [x] 1.4 Implement upload-intent validation for role, purpose, allowlisted MIME type, and 10 MiB per-file size.
- [x] 1.5 Implement upload-completion `HEAD` verification, ownership/state checks, atomic attachment-ID association, and the 10-file final-group cap on parent saves.
- [x] 1.6 Implement download authorization using published company-item visibility and the existing task/submission visibility rules; return metadata without permanent URLs.
- [x] 1.7 Implement unlink/delete state, COS deletion retries, and cleanup of unlinked objects after 24 hours.
- [x] 1.8 Update OpenAPI schemas and backend documentation; retire the local multipart endpoint while retaining the legacy model for migration.

## 2. Web company-item workflow

- [x] 2.1 Add multi-file optional upload to the company-item create/edit form using upload intent, direct COS PUT, completion confirmation, and parent association.
- [x] 2.2 Display associated files in the admin editor and support removing files with backend-mediated cleanup.
- [ ] 2.3 Verify browser CORS, upload retry, filename handling, and signed download behavior against the configured bucket.

## 3. Android workflows

- [x] 3.1 Display published company-item attachments below the expanded event body, one row per file with type icon, name, and download action.
- [x] 3.2 Add optional multi-file selection/upload to task create/edit and submit the verified attachment IDs with the task definition.
- [x] 3.3 Add optional multi-file selection/upload to completion submission and associate files with that `TaskSubmission` version.
- [x] 3.4 Display task-definition and per-submission attachment groups in role-aware task detail; download through the backend-issued URL and save locally.

## 4. Verification

- [x] 4.0 Run Django configuration, migration-drift, and OpenAPI schema checks, plus Web and Android compile/build checks. (Run status is recorded in the implementation handoff.)

- [ ] 4.1 Test authorization for admin-only company-item management, published-only App event downloads, task creators/assignees/authorized viewers, and denial for unrelated users or Web task access.
- [ ] 4.2 Test wrong purpose/owner/state, expired URLs, MIME/size/count limits, mismatched COS `HEAD`, duplicate/reused attachment IDs, and atomic parent-save failure.
- [ ] 4.3 Test submission revision preserves each result version's attachments and task-definition attachment edits follow reapproval rules.
- [ ] 4.4 Test unlink deletion, COS deletion retry, and 24-hour unlinked-object cleanup without deleting linked files.
- [ ] 4.5 Run end-to-end browser and Android upload/download checks with private-bucket credentials and verify details never expose permanent COS URLs.

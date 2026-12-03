## Why

Pandora has COS credentials, the SDK dependency, and a working bucket, but no business attachment flow uses them. The backend's existing company-item upload still writes to local `MEDIA_ROOT`, and tasks have no file attachments. Employees need to share reference files with company events and deliver files with assigned work while keeping downloads inside existing business permissions.

## What Changes

- Add a shared attachment lifecycle backed by private COS objects and database metadata.
- Let Web administrators optionally attach multiple files to company-important items (shown as “事件纪”); let App users see and download files on published items.
- Let App users optionally attach multiple files to task definitions and each task completion submission; show both groups in the role-aware task detail.
- Issue short-lived, purpose-limited upload URLs and permission-checked download URLs from the backend. Verify completed uploads with COS `HEAD`, and associate metadata IDs with their business records.
- Use a maximum of 10 files per attachment group, 10 MiB per file, and the existing PDF/PNG/JPEG/TXT/DOC/DOCX/XLS/XLSX allowlist. Clean unlinked uploads after 24 hours.

## Non-Goals

- Attachments for daily logs, personal daily items, progress updates, avatars, or other modules.
- Public COS objects, permanent links, inline preview/editing, sharing an attachment across business objects, or Web administrator access to task files.
- Push notifications, malware scanning, or a local-server file proxy.

## Capabilities

- `business-file-attachments`: secure uploads, metadata lifecycle, association validation, downloads, and cleanup.
- `company-important-items`: optional Web-managed event attachments and mobile display/download.
- `task-dispatch-and-acceptance`: optional task-definition and completion-submission attachments under existing task visibility and workflow rules.

## Impact

- Requirements: `docs/requirements/01-task-creation-and-acceptance.md`, `02-home-four-panels.md`, and `05-web-admin-console.md`.
- Backend: shared COS storage service, attachment metadata and typed business associations, new signed URL APIs, task/company-item serializers and authorization, cleanup and deletion retries. Retire the local company-item multipart routes while retaining the old model only as a safe migration source.
- Clients: Web company-item create/edit; Android company-item expansion/download; Android task create/edit, submission, and task detail.
- GitHub Issue publication is intentionally deferred per the product owner's project workflow; no issue number is assumed by this proposal.

## Migration and rollout

The local SQLite inventory has no old company-item attachment rows, and `backend/media/` is absent. Production data is not available for inspection; therefore the legacy model remains temporarily. `migrate_legacy_company_item_attachments` copies any server rows and files to COS, verifies each object, and creates typed links. Deployment backs up the database and media directory, runs this migration, and removes local copies only after the new service passes its health check. The command can be safely retried after a partial deployment.

Configure production COS variables in the secure deployment environment before using signed URLs. Roll out the database schema and backend before using updated Web/Android clients. Keep CORS scoped to known Web origins and methods; deletion remains backend-mediated. Schedule `cleanup_business_attachments` to remove expired unlinked objects and retry queued deletions.

## Open questions before production use

- Confirm the production bucket remains private and that its CAM policy and CORS origins match the server and Web domain.
- Confirm the production legacy-row migration result from the deployment log; the local inventory is empty, but production has not been inspected.
- Exercise signed upload, completion, download, and cleanup against production credentials before broad employee rollout.

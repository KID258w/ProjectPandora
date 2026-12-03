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
- Backend: shared COS storage service, attachment metadata and typed business associations, new signed URL APIs, task/company-item serializers and authorization, cleanup and deletion retries. The existing local company-item multipart endpoint/model must be inspected and retired or migrated safely.
- Clients: Web company-item create/edit; Android company-item expansion/download; Android task create/edit, submission, and task detail.
- GitHub Issue publication is intentionally deferred per the product owner's project workflow; no issue number is assumed by this proposal.

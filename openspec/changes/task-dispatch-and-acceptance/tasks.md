## 1. Task domain and authorization

- [x] 1.1 Implement standalone task records with one creator and required primary assignee, required title/details/deadline, optional expected-deliverable text, and optional non-relational association note.
- [x] 1.2 Implement server-side assignment validation for Founder, Department Manager (self, same-department Team Leaders, or other-department Department Managers), Team Leader, and Employee scopes.
- [x] 1.3 Implement direct-supervisor lookup and approval records, including pending queues, required return reason, edit/resubmit, and reapproval for key changes.
- [x] 1.4 Enforce creator, assignee, direct-supervisor, direct-dispatcher, and read-only hierarchical visibility for task APIs.
- [x] 1.5 Add nullable `estimated_start_at` to tasks and task API responses; validate it does not exceed `due_at`, record edits in task history, and require reapproval when the planned schedule changes.

## 2. Execution and lifecycle

- [x] 2.1 Implement binary completion status and append-only text updates with author/timestamp; do not implement percentage progress or parent-task aggregation.
- [x] 2.2 Implement the separate completion-submission form and record; validate deliverable information only when the task specified expected deliverables.
- [x] 2.3 Implement direct-dispatcher accept/return, required return reason, and resubmission; self-assigned tasks are completed by their assignee without self-acceptance.
- [x] 2.4 Implement task-definition editing, reapproval for key post-approval changes, and auditable edit history.
- [x] 2.5 Implement reason-required cancellation of only the direct-dispatcher's unfinished task; preserve the record and do not cascade.
- [x] 2.6 Implement in-app notifications with unread/read state, including direct-supervisor approval notices, approval outcome notices for the creator, and assignment notices after another user's task is approved and visible to its assignee; preserve other lifecycle reminders as applicable.
- [x] 2.7 Implement cancellation, result-submission, acceptance, and return notification events; resolve superseded notices without changing their read state, and exclude resolved notices from unread counts and unread-only queries.
- [x] 2.8 Store task-history tag changes as ordered ID/name snapshots and display legacy and current snapshots by tag name in the App.
- [x] 2.9 Store task-history assignee changes as ID/display-name snapshots and display legacy and current snapshots by assignee name in the App.

## 3. Android task workflows

- [ ] 3.1 Build ordinary task-center lists for approved “我的任务” and “我创建的”; keep approval queues out of these lists.
- [ ] 3.2 Build unified creation form with one role-bounded multi-select assignee field (including Department Manager-to-other-Department-Manager assignment) and optional association note; allow employees to create self-assigned work.
- [ ] 3.3 Build a separate Approval Center with role-appropriate queues, reasoned return, edit/resubmit, and key-change reapproval interactions.
- [ ] 3.4 Build task detail, text-update history, completion submission, direct-dispatcher acceptance/return, and self-completion flows.
- [ ] 3.5 Build read-only subordinate-task inspection without granting workflow actions; limit selectable objects to authorized descendants.
- [ ] 3.6 Add one ordinary-list filter form for task scope, inclusive estimated-start and deadline ranges, and completion status; add one subordinate-list filter form for assigned/created task scope, both inclusive date ranges, completion status, and employee-name search limited to authorized descendants. Exclude tasks without estimated start when that range is active. Keep approval queues outside these filters and preserve the distinction between assignment-recipient and subordinate-view permissions.
- [ ] 3.7 Place Approval Center and subordinate-inspection shortcuts in the task-center top-right area; use a fixed bottom-right creation FAB on ordinary lists and hide it from approval, detail, and create/edit screens.
- [x] 3.8 Make task detail sections role-aware; remove the standalone start button, `/start/` API, and `started_at` field because the MVP has no separate start state.
- [x] 3.9 Add estimated-start and deadline date/time wheels with minute precision to the task form, and year/month/day wheels with day precision to ordinary and subordinate estimated-start/deadline filters.
- [x] 3.10 Render ordinary and subordinate task lists as one horizontally scrollable aligned table with title, creator, assignee, estimated start, deadline, and completion status; preserve task-detail navigation and the separate Approval Center layout.
- [ ] 3.11 Display a computed red overdue tag in task-list rows for approved, active, unfinished tasks past their deadline, without changing completion filters or adding a database status.

## 4. Verification

- [x] 4.1 Test the role assignment matrix (including Founder's company-wide scope and Department Manager-to-other-department-Manager assignment), creator-supervisor approval, Founder bypass, pre-approval visibility, self-assignment, and out-of-scope access denial.
- [x] 4.2 Test text-only updates, distinct create/complete forms, deliverable validation, return reason, acceptance, and self-completion.
- [x] 4.3 Test key-change reapproval, cancellation reason, no cancellation cascade, and retention of audit history.
- [x] 4.4 Run end-to-end Founder → Department Manager → Team Leader → Employee approval, execution, and acceptance scenarios.

## 5. Prototype scope

- [x] 5.1 Update the local Android demo task center to demonstrate the confirmed task lists, approval, unified creation, text association, execution update, completion submission, and ordinary assignment to another department's manager without a dedicated marker or entry. This prototype item does not count as production implementation of sections 1–4.
- [x] 5.2 Update the local Android demo task lists with completion filters and subordinate object selection with employee-name search; default subordinate inspection to assigned tasks. This prototype item does not count as production implementation of sections 1–4.
- [x] 5.3 Separate the prototype Approval Center from ordinary task lists, hide completion filters there, and show creator tasks in “我创建的” only after approval (Founder bypasses approval). This prototype item does not count as production implementation of sections 1–4.
- [x] 5.4 Update the Android prototype so Founder can select any company member as a task assignee while other roles retain their existing assignment scopes. This prototype item does not count as production implementation of sections 1–4.
- [x] 5.5 Update the Android prototype with a fixed bottom-right task-creation plus button, top-right Approval Center/subordinate shortcuts, and consolidated ordinary/subordinate filter forms while preserving the assignment and visibility permission scopes. This prototype item does not count as production implementation of sections 1–4.
- [x] 5.6 Add an assigned/created task-scope option to the subordinate filter form, defaulting to assigned tasks; show only approved tasks and retain the existing authorized-descendant, deadline, and completion filters. This prototype item does not count as production implementation of sections 1–4.

## Issue 11 follow-up: secondary assignees and Founder selector

The checked items below record the earlier primary/secondary implementation. Product update 7 supersedes its primary/secondary permission and notification rules; the database relations remain only for compatibility.

- [x] 6.1 Add a secondary-assignee many-to-many relation while retaining `tasks_task.assignee_id` as the required primary assignee; enforce unique task/user pairs and prevent overlap with the primary assignee.
- [x] 6.2 Extend task create/edit/detail/list APIs and history snapshots for `secondary_assignee_ids`; apply the same role eligibility, enabled-account, reapproval, and authorized-subordinate rules to all assignees.
- [x] 6.3 Allow primary and secondary assignees to append progress updates; restrict result submission/resubmission and acceptance outcome notifications to the primary assignee.
- [x] 6.4 Send assignment notices after approval, omitting the creator when they are the primary assignee. Send cancellation notices to every primary or secondary assignee other than the creator. Preserve each recipient's read and resolved state.
- [ ] 6.5 Build the Founder selector with a searchable, expandable organization tree and readable text/selection contrast; keep other roles on searchable flat candidate lists.
- [x] 6.6 Include tasks in each primary or secondary assignee's “我的任务” and work-view bars; keep view dynamics attributed to the actual operator and avoid duplicate task bars.
- [x] 6.7 Add backend coverage for assignment eligibility, notifications, permissions, history, lists and work views; synchronize API/database/requirements and the work-view change.
- [ ] 6.8 Verify the Android selector, progress and submission controls, and notification integration on a device.

## Product update: equal multi-assignee result workflow

- [x] 7.1 Update the task requirement, API contract, database design, and this change to remove primary/secondary business roles and define first-submitter ownership.
- [x] 7.2 Normalize task create/edit/list/detail and history APIs around `assignee_ids` / `assignees`; keep old persisted assignment data and legacy API aliases compatible.
- [x] 7.3 Allow any assignee to submit the first result; lock later submissions to that first submitter after a return, while allowing all assignees to add progress until completion or cancellation.
- [x] 7.4 Send acceptance/return notices only to the actual submitter, preserve assignment/cancellation notice fan-out to all assignees, and attribute dynamics to the actual actor.
- [x] 7.5 Update Android task creation/editing, list/detail display, and submission controls to show one multi-select assignee field and enforce the first-submitter flow.
- [x] 7.6 Run backend static/schema checks, OpenSpec validation, and an Android compile.
- [ ] 7.7 Manually verify multi-assignee creation, result return/re-submit ownership, notices, and progress lock after completion on a device.

## Why

The task workflow has been simplified after product-owner review. Work decomposition happens in meetings and should not create a physical task tree in the app. The product needs one consistent task-creation flow, explicit supervisor approval, clear ownership, text-only execution updates, and direct-dispatcher acceptance.

## What Changes

- Define task creation with one required, multi-select assignee field; all selected people have equal permissions, subject to the existing role-bounded candidate rules.
- Give the Founder assignee selector both a searchable organization tree and a name/role search; retain a searchable flat candidate list for other roles and keep its text readable.
- Require approval from the creator's direct supervisor for every task they create; Founder-created tasks bypass approval.
- Define task notifications for direct-subordinate approvals, approval results sent to creators, and newly approved work sent separately to all assignees; send a result's acceptance outcome only to that result's submitter and keep notification read state separate from task workflow state.
- Add a dedicated Approval Center for creator/approver queues; keep only approved tasks in `Created by Me` and `My Tasks`.
- Use one filter form for ordinary task scope, estimated-start and deadline ranges, and completion state; subordinate inspection adds a task scope toggle (`承担的任务` / `创建的任务`, default assigned) and employee-name selection restricted to authorized descendants. Keep approval queues outside ordinary task filters.
- Mark approved, active, unfinished tasks past their deadline with a small red “逾期” tag in ordinary and authorized subordinate task lists; compute the tag in the App without adding a persisted task status.
- Add an optional estimated start date/time to task definitions. Use date and time wheels with minute precision for estimated start and deadline; use day-only date wheels for task-list estimated-start and deadline filters.
- Place Approval Center and subordinate-inspection shortcuts in the task-center top-right area, with a fixed bottom-right plus button for task creation on ordinary lists.
- Replace task percentage progress with timestamped text updates; all assignees can update progress and initially submit results. The first submitter owns any returned-result revision and resubmission. Other assignees may continue progress updates while the task is unfinished, but not submit another result after the first submission.
- Present task details according to the viewer's relationship to the task; remove the standalone start-time action because task execution has no separate start state in the MVP.
- Keep association to prior work as optional explanatory text, not a task relationship.
- Retain direct-dispatcher completion acceptance/return, required return reasons, and non-cascading cancellation.
- Allow authorized leaders to inspect subordinate task records read-only without inheriting workflow powers.
- Keep assignments between Department Managers in different departments within the unified task-creation flow; permission and visibility details are specified by `cross-department-coordination`.

## Capabilities

### New Capabilities
- `task-dispatch-and-acceptance`: Unified task creation, approval, assignment, execution updates, completion submission, acceptance, and cancellation.

### Modified Capabilities
- `task-dispatch-and-acceptance`: replace primary/secondary assignee permissions with equal multi-assignee permissions and bind returned-result resubmission and acceptance notices to the first submitter.

## Impact

- Source requirement: `docs/requirements/01-task-creation-and-acceptance.md`.
- Affects Django task and approval APIs, existing task-assignee storage, authorization, task history, notification fan-out, work-view task queries, and Android task-center/Home notification screens. The current schema already stores multiple assignees, so no assignment-data migration is required; existing `TaskSubmission.submitted_by` records identify the first submitter.
- Depends on identity and organization relationships to resolve the creator's direct supervisor and permitted assignees.
- Department Manager assignments to another department's manager use the same endpoint, form, approval lifecycle, task lists, and completion handling; see `cross-department-coordination`.

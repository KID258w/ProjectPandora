## ADDED Requirements

### Requirement: Task definitions may include optional attachments
The task create/edit form SHALL allow the authorized creator to attach multiple files to the task definition. Task details SHALL show each file's type icon, name, and download action to users who can view that task. Changing task attachments after approval SHALL follow the existing reapproval rule for task-definition changes.

#### Scenario: Creator creates a task with attachments
- **WHEN** an authorized user creates a task with multiple verified task-definition attachment IDs
- **THEN** the task is saved with those attachments, which become visible only when the task itself is visible under its approval state

#### Scenario: Creator changes attachments on an approved task
- **WHEN** the creator adds or removes a task-definition attachment after approval
- **THEN** the change follows the existing approval workflow for a changed task definition and is hidden from assignees until approved again

#### Scenario: Authorized user downloads a task attachment
- **WHEN** a user who can view the task requests one of its definition attachments
- **THEN** the backend reuses the task visibility authorization and returns a short-lived download URL

### Requirement: Completion submissions may include their own attachments
Each completion submission SHALL optionally include multiple files linked to that submission record. The task detail SHALL show attachments alongside the corresponding submission to users authorized to view that task and submission. A resubmission after return SHALL create its own attachment set without replacing files on the earlier submission.

#### Scenario: Assignee submits completion with multiple files
- **WHEN** an assignee submits completion details with multiple verified submission attachment IDs
- **THEN** the backend links the files to that submission and presents them with its completion details to the direct dispatcher and other authorized task viewers

#### Scenario: First submitter resubmits a returned result
- **WHEN** the first submitter resubmits a returned completion result with a changed attachment set
- **THEN** the new submission retains its own files while the earlier submission and its files remain associated with the earlier result

#### Scenario: Another assignee attempts to replace returned-result files
- **WHEN** an assignee other than the first submitter tries to revise or replace attachments on the returned submission
- **THEN** the system rejects the operation and preserves the submission and attachment associations

#### Scenario: User downloads a submission attachment
- **WHEN** an authorized task viewer selects a file listed under a completion submission
- **THEN** the backend checks task and submission visibility and returns a short-lived download URL

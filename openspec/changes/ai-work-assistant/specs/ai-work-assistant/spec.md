## ADDED Requirements

### Requirement: Authenticated mobile users can access the AI assistant
The system SHALL provide a general-purpose AI chat entry in the authenticated Android app. The Web administrator console SHALL NOT expose user conversations, messages, or attachments.

#### Scenario: User opens the AI assistant
- **WHEN** an authenticated business user opens AI Map
- **THEN** the system shows the AI assistant conversation list and a new-conversation action

#### Scenario: Administrator requests a user's conversation
- **WHEN** a Web administrator requests an AI conversation or attachment
- **THEN** the system denies access and returns no user AI data

### Requirement: Users manage independent conversations and editable titles
The system SHALL allow a user to create, list, resume, rename, and delete multiple conversations. A new conversation SHALL use no messages or attachments from another conversation. The system SHALL generate a title after the first exchange and SHALL preserve a user-edited title.

#### Scenario: User starts and resumes a conversation
- **WHEN** a user sends a message in a new conversation and later reopens it
- **THEN** the system restores only that conversation's messages and attachment metadata

#### Scenario: User edits an automatically generated title
- **WHEN** a user saves a new title for their conversation
- **THEN** the new title is shown in the list and is not overwritten by later messages

#### Scenario: User deletes a conversation
- **WHEN** the owner deletes a conversation
- **THEN** it is removed from their list and excluded from future model context, and its COS attachments enter cleanup

### Requirement: Users chat with DeepSeek using messages and supported attachments
The system SHALL let a user send non-empty text, attachments, or both, with up to five supported attachments per message and no file larger than 20 MB. Original files SHALL be stored in private COS and sent to DeepSeek by the backend only after the user completes upload and grants data-processing consent.

#### Scenario: User sends a message with attachments
- **WHEN** the owner sends text with up to five supported files of at most 20 MB each
- **THEN** the system stores the files in private COS, associates them with the message, and submits them to DeepSeek for processing

#### Scenario: User sends a file without text
- **WHEN** the owner sends a message with no text and at least one valid attachment
- **THEN** the system accepts the message and submits its attachments to DeepSeek

#### Scenario: User selects an invalid attachment
- **WHEN** a file has an unsupported type, exceeds 20 MB, or the message exceeds five attachments
- **THEN** the system rejects it and sends none of the invalid file to DeepSeek

#### Scenario: User attempts to attach another user's file
- **WHEN** a message references an attachment not owned by the current user or conversation
- **THEN** the system rejects the request and sends no such file to DeepSeek

### Requirement: AI requests use only the current conversation and explicit user content
Before the first model request, the system SHALL explain that chat text and selected files may be sent to DeepSeek and SHALL record the user's confirmation. The backend SHALL use only the current conversation history and its user-provided files; it SHALL NOT read Pandora task, log, organization, or employee data automatically. Model credentials SHALL remain server-side.

#### Scenario: User has not accepted the data notice
- **WHEN** a user tries to send a message before confirming the current data-processing notice
- **THEN** the system requests confirmation and sends neither message nor attachment to DeepSeek

#### Scenario: User continues an existing conversation
- **WHEN** a user sends a new message in an existing conversation
- **THEN** the backend sends that conversation's history and does not include any other conversation or Pandora business data

### Requirement: Chat generation has visible progress and recoverable outcomes
The system SHALL stream generated text to the app and allow the user to stop generation, copy a completed answer, or request a regenerated answer. Upload and model failures SHALL be visible and SHALL NOT be presented as successful answers.

#### Scenario: User stops generation
- **WHEN** the user stops an in-progress answer
- **THEN** the app stops displaying new tokens and the backend marks the answer as stopped or incomplete

#### Scenario: User regenerates an answer
- **WHEN** the user requests regeneration for a prior user message
- **THEN** the system creates a new answer associated with that user message without duplicating the user message

#### Scenario: DeepSeek returns an error
- **WHEN** DeepSeek times out, rejects a request, or is unavailable
- **THEN** the app shows a retryable error and does not fabricate a completed answer

### Requirement: AI output does not change Pandora business records
The AI assistant SHALL NOT automatically create or modify tasks, progress, acceptance records, daily logs, or other formal business records.

#### Scenario: User asks for a business action
- **WHEN** the assistant returns text in response to a user request
- **THEN** the system stores and displays it as chat content without changing any formal business record

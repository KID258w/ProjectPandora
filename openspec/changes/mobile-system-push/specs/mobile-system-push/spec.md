# Spec Delta

## Purpose

Deliver Pandora task reminders through Android system notifications while retaining the existing in-app notification list as the authoritative history and unread-state source.

## ADDED Requirements

### Requirement: Android devices are associated with the signed-in Pandora account
The Android app SHALL register a device with the push service after a valid business account session is established and bind the device to that account's stable internal identifier.

#### Scenario: User signs in or restores a session
- **WHEN** the app has a valid signed-in business user and push configuration is present
- **THEN** it registers the device and binds the device to that user's stable internal identifier

#### Scenario: User signs out or changes account
- **WHEN** the user signs out or the active account changes
- **THEN** the device is unbound from the previous account or rebound to the new account before it receives account-targeted pushes

#### Scenario: EMAS device registration temporarily fails
- **WHEN** device registration reports a failure
- **THEN** the Android app logs the error code and message and lets the EMAS SDK manage registration retries without issuing duplicate `register()` calls

#### Scenario: EMAS account binding temporarily fails
- **WHEN** account binding or unbinding fails
- **THEN** the Android app retries the account operation with bounded backoff and logs each retry outcome

#### Scenario: App returns to the foreground
- **WHEN** the Android app returns to the foreground with an active Pandora account session
- **THEN** it immediately reconciles device registration and account binding with the current Pandora account

### Requirement: New task notifications trigger an Android system notification
The backend SHALL make one EMAS notification attempt for each newly persisted task notification after its database transaction commits; a duplicate notification event SHALL NOT trigger another attempt.

#### Scenario: A new task notification is committed
- **WHEN** a task workflow creates a new notification for a recipient
- **THEN** the backend sends a generic Android system notification to devices bound to that recipient's Pandora account

#### Scenario: The same notification event is created again
- **WHEN** an existing event key is requested again
- **THEN** the backend does not send a duplicate system notification

#### Scenario: The database transaction rolls back
- **WHEN** the transaction that created a task notification rolls back
- **THEN** the backend does not send a system notification for that notification

### Requirement: Task notifications use a heads-up-capable Android channel
The Android app SHALL create the task notification channel with high importance, and the backend SHALL target the same channel ID so Android can present a heads-up notification when device and user settings allow it.

#### Scenario: A task notification arrives while heads-up notifications are allowed
- **WHEN** Android displays a Pandora task notification and the user/device permits interruption
- **THEN** it uses the high-importance `pandora_task_notifications_high` channel and may appear as a heads-up banner

### Requirement: Task reminders use vendor message categories and presentation levels
The backend SHALL classify task reminders sent through the Huawei, OPPO, and vivo vendor channels using the task reminder categories configured for the Pandora app, and SHALL request OPPO banner presentation.

#### Scenario: A task reminder is routed through Huawei, OPPO, or vivo
- **WHEN** EMAS sends a Pandora task reminder through a Huawei, OPPO, or vivo vendor channel
- **THEN** the request uses Huawei category `WORK`, OPPO category `TODO` with notification level `16`, and vivo category `TODO`, respectively
- **AND** OPPO banner presentation is subject to the required vendor permission and device settings

### Requirement: Push failures do not change in-app notification behavior
The system SHALL preserve the task notification record and its existing unread and resolved behavior when EMAS is unconfigured, unavailable, or rejects a push request.

#### Scenario: Push configuration is missing or the provider call fails
- **WHEN** a task notification is created while the push provider is unavailable or incompletely configured
- **THEN** the in-app notification remains available and the failure is logged without failing the task workflow

#### Scenario: Android notification permission is denied
- **WHEN** a device is registered but Android does not grant notification permission
- **THEN** the app retains the in-app notification while the operating system may suppress its system notification

### Requirement: System notification content protects task details
System notifications SHALL use generic title and body text and SHALL NOT disclose task titles, approval comments, cancellation reasons, or submission content on the lock screen.

#### Scenario: A task lifecycle event is pushed
- **WHEN** the backend sends a task reminder
- **THEN** the visible title and body direct the user to Pandora without exposing protected task details

### Requirement: Local test pushes target one Pandora account
Developers SHALL be able to send a local test system notification to one business user's bound Android devices without adding a public push-test API.

#### Scenario: Developer sends a test push
- **WHEN** a developer invokes the local backend test command with a business user identifier and valid EMAS credentials
- **THEN** EMAS receives a test notification targeted only to that Pandora account

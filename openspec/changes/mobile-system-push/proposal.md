# Proposal

## Why

Task notifications currently exist only in Pandora's in-app notification list. Users can miss time-sensitive task updates while Pandora is in the background, so the Android app needs an operating-system notification channel that works with the Huawei, OPPO, and vivo integrations already configured in EMAS.

## What Changes

- Add EMAS Android push registration and bind the signed-in Pandora user's stable database ID to the device; unbind the device account on logout.
- Send a generic system notification for each newly created task notification after its database transaction commits. Pandora's existing notification record remains the source of truth for history and unread state.
- Add a local backend command for sending a test notification to a specified Pandora user account.
- Document local-only Android and backend credentials and the phone-to-local-backend test flow.
- This change covers local end-to-end validation with an Android device. Server deployment configuration will be handled after that validation succeeds.

## Capabilities

### New Capabilities
- `mobile-system-push`: Register Android devices with EMAS, associate them with signed-in Pandora accounts, deliver task notification reminders through system notifications, and support a local test push.

### Modified Capabilities
- None.

## Impact

- Android: EMAS Android SDK and Huawei, OPPO, and vivo adapters; application startup, notification permission, account-session lifecycle, and notification click handling.
- Backend: EMAS Push OpenAPI client, environment settings, transaction-safe task-notification dispatch, and a local management command.
- Configuration and documentation: `backend/.env.example`, Android local build properties template, task-notification requirements, backend design notes, and OpenSpec artifacts. No public API endpoint is introduced, so Swagger contracts remain unchanged.

# Design

## Context

See `proposal.md` for motivation and `specs/mobile-system-push/spec.md` for observable behavior. Pandora already stores task notifications in `TaskNotification`; task workflow code creates these records in multiple places. The Android app uses one `BusinessUser` session model and one `AccountViewModel` lifecycle. There is no task queue or push provider integration today.

## Goals / Non-Goals

**Goals:**

- Keep `TaskNotification` as the authoritative record and add EMAS as a delivery channel.
- Deliver to a user's Android devices through EMAS account targeting, using the existing Pandora user primary key as the account identifier.
- Make local verification possible without a new public API.

**Non-Goals:**

- Production server deployment, GitHub Actions secret wiring, and rollout are a later phase after local end-to-end validation.
- Push support for logs, comments, or non-task notifications is not part of this change.
- This change does not add a queue service, retry store, or push-delivery history table.

## Decisions

1. **Use the EMAS Android SDK 4.0.1 and the configured Huawei, OPPO, and vivo adapters.** Add the Alibaba Maven repository and Huawei Maven repository. Initialize the SDK in a custom `Application`; register the device only after a valid account session exists, then bind the stable Pandora user ID. Register vendor adapters after core registration. Request Android notification permission from the active activity. Use a dedicated high-importance notification channel with the ID `pandora_task_notifications_high`, shared with backend push parameters. Android preserves existing channel importance after creation, so use a new ID when raising the importance for already-installed clients; users and OEM system settings can still suppress heads-up presentation.

2. **Keep credentials outside tracked source files.** Read the EMAS client AppKey/AppSecret and vendor client registration values from ignored `android/local.properties` or Gradle properties. Read the EMAS OpenAPI RAM AccessKey ID/Secret and EMAS AppKey from `backend/.env`. The server AccessKey is separate from the EMAS app and vendor credentials and is never sent to Android.

3. **Dispatch only newly created task notification records after commit.** Route all creation through the existing `create_task_notification` helper, including approval-round creation. After `get_or_create` returns a newly created record, register a Django `transaction.on_commit` callback to call EMAS. Duplicate event keys do not send again; transaction rollback discards the callback. Provider errors are caught and logged so they do not roll back or fail the business workflow.

4. **Use the Alibaba Cloud Push OpenAPI Python SDK and account targeting.** The backend uses the `alibabacloud-push20160801` client, `Push` with `PushType=NOTICE`, `DeviceType=ANDROID`, and `Target=ACCOUNT`. Push targets are the same internal user ID bound by the Android app. Requests include offline storage, the shared high-importance notification channel, Huawei's `WORK`, OPPO's `TODO`, and vivo's `TODO` task reminder categories. OPPO also requests notification level `16` for banner presentation; this requires the corresponding OPPO platform permission and does not bypass device-side notification settings. `AndroidPopupActivity` plus generic popup title/body supports offline vendor-channel notification clicks; these parameters do not set Android's heads-up importance. The visible text is generic; extra parameters carry only notification/task IDs. Huawei and vivo category IDs match the task reminder selections configured for the app in EMAS.

5. **Use a management command for local test delivery.** `python manage.py send_push_test --user-id <id>` sends one generic notification to that user's bound Android devices. No unauthenticated or debug-only public endpoint is added, so no Swagger change is needed.

6. **Use a bounded synchronous OpenAPI call in the post-commit callback.** This keeps the local implementation small and avoids introducing Celery or another queue before the first end-to-end validation. Set finite connection/read timeouts and swallow provider failures after logging; the trade-off is that the originating request may take slightly longer when EMAS is slow.

7. **Recover Android account binding without fighting EMAS SDK 4.x retries.** The EMAS Android 4.x SDK owns device-registration retry and connection recovery, so Pandora logs registration failures and does not repeatedly call `register()` or use removed 3.x reconnect controls. Retry account-binding failures with a finite in-process backoff, and reconcile the account whenever the app returns to the foreground. This improves session recovery while the app process is alive; it cannot keep the process or EMAS long connection alive against device power-management policies and does not replace vendor delivery when the connection is unavailable.

## Risks / Trade-offs

- **A device may be registered but cannot display notices** → request `POST_NOTIFICATIONS` on Android 13+ and document notification-permission/device-side checks.
- **A vendor-specific adapter may not register on a different phone brand** → keep Huawei, OPPO, and vivo adapters optional at runtime and validate the matching adapter using `EMAS_PUSH` logs on each phone.
- **A process may stop after commit but before the provider call completes** → the in-app record remains safe and visible; durable retries are deferred until the local path proves a need for a queue/outbox.
- **Local keys may be omitted** → Android push registration is skipped when required app config is absent; backend push sends are skipped with a warning when server settings are incomplete. A local test command reports missing settings explicitly.

## Migration Plan

No database migration is required. Install the backend SDK, add local `.env` values, add local Android Gradle properties, build and install the debug APK, register/bind the device by logging in, then run the local test command and create one real task notification. Deployment settings and GitHub Actions configuration follow only after this local flow succeeds.

# Tasks

## 1. Backend delivery

- [x] 1.1 Add the Alibaba Cloud Push SDK settings and account-targeted notification client, plus a local single-user test command; verify client parameters and missing-credential behavior with focused backend tests.
- [x] 1.2 Dispatch only newly created `TaskNotification` records through `transaction.on_commit`, route approval notifications through the shared creator, and preserve task workflows when EMAS fails; verify new, duplicate, rollback, and provider-error cases.
- [x] 1.3 Add backend `.env.example` keys and local test instructions; verify `python manage.py send_push_test --help` and Django system checks.
- [x] 1.4 Include Huawei `WORK`, OPPO `TODO` with banner notification level `16`, and vivo `TODO` categories in EMAS push requests; document OPPO permission and device-setting requirements.

## 2. Android registration and account binding

- [x] 2.1 Add the EMAS 4.0.1 core, Huawei, OPPO, and vivo SDK dependencies and local-only Gradle property wiring; verify `:app:assembleDebug` resolves all dependencies.
- [x] 2.2 Initialize push, request Android notification permission, register the selected vendor adapters, and bind/unbind the stable Pandora user ID across login, restored session, logout, and account changes; verify account ID mapping and app compilation.
- [x] 2.3 Add vendor notification helper activity and receiver, plus Android property template and setup/logcat guidance; verify manifest merge and app compilation.
- [x] 2.4 Reconcile the account when the app returns to the foreground, retry account-binding failures with bounded backoff, and log registration errors while relying on the EMAS SDK 4.x registration retry; verified with `:app:assembleDebug`.
- [x] 2.5 Create a high-importance Android notification channel with a new ID and update the backend to target the matching ID; document that device/user settings control heads-up presentation; verified with `:app:assembleDebug`.

## 3. Requirements and local end-to-end validation

- [x] 3.1 Update task, backend, and database design documents to describe system push alongside the in-app notification source of truth; verify no documentation says task notifications are in-app only.
- [ ] 3.2 Build/install the configured debug APK, connect the phone to the local backend, bind a Pandora account, run the targeted test push, and create a task notification; verify receipt on the phone and in-app history remains intact.
- [x] 3.3 Validate the OpenSpec change and run focused backend and Android build checks; record any local-device or credential prerequisites still preventing end-to-end completion.

## Local end-to-end status

The focused backend tests, Android account mapping test, debug APK build, and strict OpenSpec validation pass. The local backend and Android client configuration are now populated, and the OPPO app can log in to the local backend with notification permission granted. Real delivery is still pending because the RAM sub-user behind the backend AccessKey receives `NoPermission` / `ImplicitDeny` for `mpush:Push`; the backend logs show task notifications are saved while the EMAS request is rejected. Complete task 3.2 after granting this action and verifying a test push and task notification on the phone.

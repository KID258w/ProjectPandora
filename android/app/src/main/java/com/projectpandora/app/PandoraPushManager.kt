package com.projectpandora.app

import android.Manifest
import android.app.Activity
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.util.Log
import androidx.core.content.ContextCompat
import com.alibaba.sdk.android.push.CloudPushService
import com.alibaba.sdk.android.push.CommonCallback
import com.alibaba.sdk.android.push.IPushPermissionCallback
import com.alibaba.sdk.android.push.huawei.HuaWeiRegister
import com.alibaba.sdk.android.push.noonesdk.PushServiceFactory
import com.alibaba.sdk.android.push.register.OppoRegister
import com.alibaba.sdk.android.push.register.VivoRegister

object PandoraPushManager {
    private const val TAG = "PandoraPush"
    private const val PERMISSION_REQUEST_CODE = 7412
    private const val PREFERENCES = "pandora_push"
    private const val PERMISSION_REQUESTED_KEY = "notification_permission_requested"
    private val retryDelaysMillis = longArrayOf(2_000L, 5_000L, 15_000L, 30_000L, 60_000L)
    private val mainHandler = Handler(Looper.getMainLooper())

    @Volatile private var application: PandoraApplication? = null
    @Volatile private var initialized = false
    private var registering = false
    private var registered = false
    private var desiredAccount: String? = null
    private var boundAccount: String? = null
    private var bindingAccount = false
    private var bindingRetryAttempt = 0
    private var bindingRetryTask: Runnable? = null

    internal fun markInitialized(app: PandoraApplication) {
        application = app
        initialized = true
    }

    /** Starts push registration only after a signed-in Pandora user is available. */
    fun syncAccount(activity: Activity, accountId: Long?) {
        if (Looper.myLooper() != Looper.getMainLooper()) {
            mainHandler.post { syncAccount(activity, accountId) }
            return
        }
        if (!initialized) return
        Log.i(TAG, "EMAS account state synchronization requested")
        val requestedAccount = accountId?.toString()
        if (desiredAccount != requestedAccount) {
            desiredAccount = requestedAccount
            cancelBindingRetry(resetAttempts = true)
        }
        requestNotificationPermissionIfNeeded(activity)

        // A foreground transition is an opportunity to recover account binding immediately.
        cancelBindingRetry(resetAttempts = true)
        if (registered) {
            syncBinding()
        } else if (!registering) {
            registerDevice()
        }
    }

    private fun registerDevice() {
        val app = application ?: return
        registering = true
        try {
            val pushService = PushServiceFactory.getCloudPushService()
            pushService.register(app, object : CommonCallback {
                override fun onSuccess(response: String?) {
                    mainHandler.post {
                        registering = false
                        registered = true
                        Log.i(TAG, "EMAS device registration succeeded")
                        registerConfiguredVendorChannels(app)
                        syncBinding()
                    }
                }

                override fun onFailed(errorCode: String?, errorMessage: String?) {
                    mainHandler.post {
                        // EMAS SDK 4.x retries registration internally. Recalling register()
                        // here can produce PUSH_20110 and interrupt that retry flow.
                        Log.e(TAG, "EMAS device registration failed; SDK will retry: $errorCode, $errorMessage")
                    }
                }
            })
        } catch (error: Exception) {
            registering = false
            Log.e(TAG, "EMAS device registration threw an exception", error)
        }
    }

    private fun registerConfiguredVendorChannels(app: PandoraApplication) {
        if (BuildConfig.HUAWEI_APP_ID.isNotBlank()) {
            runCatching { HuaWeiRegister.register(app) }
                .onFailure { error -> Log.e(TAG, "Huawei push channel registration failed", error) }
        }
        if (BuildConfig.OPPO_APP_KEY.isNotBlank() && BuildConfig.OPPO_APP_SECRET.isNotBlank()) {
            runCatching {
                OppoRegister.register(app.applicationContext, BuildConfig.OPPO_APP_KEY, BuildConfig.OPPO_APP_SECRET)
            }.onFailure { error -> Log.e(TAG, "OPPO push channel registration failed", error) }
        }
        if (BuildConfig.VIVO_APP_ID.isNotBlank() && BuildConfig.VIVO_APP_KEY.isNotBlank()) {
            runCatching { VivoRegister.register(app.applicationContext) }
                .onFailure { error -> Log.e(TAG, "vivo push channel registration failed", error) }
        }
    }

    private fun syncBinding() {
        if (!registered || bindingAccount || desiredAccount == boundAccount) return
        cancelBindingRetry(resetAttempts = false)
        val requestedAccount = desiredAccount
        bindingAccount = true
        val callback = object : CommonCallback {
            override fun onSuccess(response: String?) {
                mainHandler.post {
                    boundAccount = requestedAccount
                    bindingAccount = false
                    cancelBindingRetry(resetAttempts = true)
                    Log.i(TAG, if (requestedAccount == null) "EMAS account unbound" else "EMAS account bound")
                    if (desiredAccount != boundAccount) syncBinding()
                }
            }

            override fun onFailed(errorCode: String?, errorMessage: String?) {
                mainHandler.post {
                    bindingAccount = false
                    Log.e(TAG, "EMAS account binding update failed: $errorCode, $errorMessage")
                    if (desiredAccount != requestedAccount) {
                        syncBinding()
                    } else {
                        scheduleBindingRetry()
                    }
                }
            }
        }
        try {
            val service = PushServiceFactory.getCloudPushService()
            if (requestedAccount == null) {
                service.unbindAccount(callback)
            } else {
                service.bindAccount(requestedAccount, callback)
            }
        } catch (error: Exception) {
            bindingAccount = false
            Log.e(TAG, "EMAS account binding update threw an exception", error)
            scheduleBindingRetry()
        }
    }

    private fun scheduleBindingRetry() {
        if (bindingRetryTask != null || bindingAccount || !registered || desiredAccount == boundAccount) return
        val delay = retryDelaysMillis.getOrNull(bindingRetryAttempt)
        if (delay == null) {
            Log.e(TAG, "EMAS account binding retries exhausted; will retry when the app returns to foreground")
            return
        }
        bindingRetryAttempt += 1
        val attempt = bindingRetryAttempt
        val retry = Runnable {
            bindingRetryTask = null
            if (registered && !bindingAccount && desiredAccount != boundAccount) {
                Log.i(TAG, "Retrying EMAS account binding, attempt=$attempt")
                syncBinding()
            }
        }
        bindingRetryTask = retry
        mainHandler.postDelayed(retry, delay)
        Log.w(TAG, "Scheduling EMAS account binding retry $attempt in ${delay}ms")
    }

    private fun cancelBindingRetry(resetAttempts: Boolean) {
        bindingRetryTask?.let(mainHandler::removeCallbacks)
        bindingRetryTask = null
        if (resetAttempts) bindingRetryAttempt = 0
    }

    private fun requestNotificationPermissionIfNeeded(activity: Activity) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU ||
            ContextCompat.checkSelfPermission(activity, Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED
        ) return

        val preferences = activity.getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE)
        if (preferences.getBoolean(PERMISSION_REQUESTED_KEY, false)) return
        preferences.edit().putBoolean(PERMISSION_REQUESTED_KEY, true).apply()

        PushServiceFactory.getCloudPushService().requestNotificationPermission(
            activity,
            PERMISSION_REQUEST_CODE,
            object : IPushPermissionCallback {
                override fun onPushPermissionForbidden() {
                    Log.i(TAG, "Android notification permission was denied")
                }

                override fun onPushPermissionGranted() {
                    Log.i(TAG, "Android notification permission was granted")
                }
            },
        )
    }

    internal fun onNotificationPermissionResult(activity: Activity, requestCode: Int) {
        if (requestCode != PERMISSION_REQUEST_CODE) return
        val granted = ContextCompat.checkSelfPermission(
            activity,
            Manifest.permission.POST_NOTIFICATIONS,
        ) == PackageManager.PERMISSION_GRANTED
        Log.i(TAG, "Android notification permission result: granted=$granted")
    }
}

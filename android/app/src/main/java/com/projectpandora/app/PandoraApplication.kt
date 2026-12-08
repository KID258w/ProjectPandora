package com.projectpandora.app

import android.app.Application
import android.app.NotificationChannel
import android.app.NotificationManager
import android.os.Build
import android.util.Log
import com.alibaba.sdk.android.push.CloudPushService
import com.alibaba.sdk.android.push.noonesdk.PushInitConfig
import com.alibaba.sdk.android.push.noonesdk.PushServiceFactory

class PandoraApplication : Application() {
    override fun onCreate() {
        super.onCreate()
        createTaskNotificationChannel()

        if (BuildConfig.EMAS_APP_KEY.isBlank() || BuildConfig.EMAS_APP_SECRET.isBlank()) {
            Log.i(TAG, "EMAS push is not configured in this local build")
            return
        }

        try {
            PushServiceFactory.init(
                PushInitConfig.Builder()
                    .application(this)
                    .appKey(BuildConfig.EMAS_APP_KEY)
                    .appSecret(BuildConfig.EMAS_APP_SECRET)
                    .build(),
            )
            if (BuildConfig.DEBUG) {
                PushServiceFactory.getCloudPushService().apply {
                    setLogLevel(CloudPushService.LOG_DEBUG)
                    setDebug(true)
                }
            } else {
                PushServiceFactory.getCloudPushService().setLogLevel(CloudPushService.LOG_ERROR)
            }
            PandoraPushManager.markInitialized(this)
        } catch (error: Exception) {
            Log.e(TAG, "EMAS push initialization failed", error)
        }
    }

    private fun createTaskNotificationChannel() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val channel = NotificationChannel(
            TASK_NOTIFICATION_CHANNEL_ID,
            getString(R.string.task_notification_channel_name),
            NotificationManager.IMPORTANCE_HIGH,
        ).apply {
            description = getString(R.string.task_notification_channel_description)
        }
        getSystemService(NotificationManager::class.java).createNotificationChannel(channel)
    }

    companion object {
        const val TASK_NOTIFICATION_CHANNEL_ID = "pandora_task_notifications_high"
        private const val TAG = "PandoraPush"
    }
}

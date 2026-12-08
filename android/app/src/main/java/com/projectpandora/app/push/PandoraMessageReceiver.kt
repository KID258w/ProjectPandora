package com.projectpandora.app.push

import android.content.Context
import android.content.Intent
import android.util.Log
import com.alibaba.sdk.android.push.MessageReceiver
import com.alibaba.sdk.android.push.notification.CPushMessage
import com.projectpandora.app.MainActivity

class PandoraMessageReceiver : MessageReceiver() {
    override fun onMessage(context: Context, message: CPushMessage) = Unit

    override fun onNotification(
        context: Context,
        title: String,
        summary: String,
        extraMap: MutableMap<String, String>,
    ) = Unit

    override fun onNotificationOpened(
        context: Context,
        title: String,
        summary: String,
        extraMap: MutableMap<String, String>,
    ) {
        Log.i(TAG, "Push notification opened")
        val intent = Intent(context, MainActivity::class.java).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            putExtra(MainActivity.EXTRA_OPEN_TASK_NOTIFICATIONS, true)
        }
        context.startActivity(intent)
    }

    override fun onNotificationRemoved(context: Context, messageId: String) = Unit

    private companion object {
        const val TAG = "PandoraPush"
    }
}

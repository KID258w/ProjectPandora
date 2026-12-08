package com.projectpandora.app

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.setValue
import com.projectpandora.app.navigation.PandoraApp
import com.projectpandora.app.PandoraPushManager
import com.projectpandora.app.ui.theme.PandoraAppTheme

class MainActivity : ComponentActivity() {
    private var openNotificationsRequestId by mutableIntStateOf(0)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        consumePushNavigation(intent)
        setContent {
            PandoraAppTheme {
                PandoraApp(openNotificationsRequestId = openNotificationsRequestId)
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        consumePushNavigation(intent)
    }

    private fun consumePushNavigation(intent: Intent?) {
        if (intent?.getBooleanExtra(EXTRA_OPEN_TASK_NOTIFICATIONS, false) == true) {
            openNotificationsRequestId++
            intent.removeExtra(EXTRA_OPEN_TASK_NOTIFICATIONS)
        }
    }

    @Suppress("DEPRECATION", "OVERRIDE_DEPRECATION") // EMAS 4.x permission request uses this request-code callback.
    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        PandoraPushManager.onNotificationPermissionResult(this, requestCode)
    }

    companion object {
        const val EXTRA_OPEN_TASK_NOTIFICATIONS = "com.projectpandora.app.OPEN_TASK_NOTIFICATIONS"
    }
}

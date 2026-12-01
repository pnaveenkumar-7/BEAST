package com.beast.mobile.notifications

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.content.ContextCompat

/** Contextual notification permission helper. Denial never blocks the rest of the app. */
class NotificationPermissionHelper(private val context: Context) {
    val permission: String
        get() = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            Manifest.permission.POST_NOTIFICATIONS
        } else {
            ""
        }

    fun isGranted(): Boolean {
        if (permission.isEmpty()) return true
        return ContextCompat.checkSelfPermission(context, permission) == PackageManager.PERMISSION_GRANTED
    }

    fun needsPermission(): Boolean = permission.isNotEmpty() && !isGranted()
}

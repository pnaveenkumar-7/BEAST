package com.beast.mobile.auth

import android.content.Context
import androidx.biometric.BiometricManager
import androidx.biometric.BiometricPrompt
import androidx.core.content.ContextCompat
import androidx.fragment.app.FragmentActivity
import com.beast.mobile.core.AppSettings

/**
 * Optional local app unlock only. Biometrics never replace the server session and no
 * biometric data is collected or stored by BEAST.
 */
class BiometricLock(
    private val context: Context,
    private val settings: AppSettings,
) {
    val isAvailable: Boolean
        get() = BiometricManager.from(context).canAuthenticate(
            BiometricManager.Authenticators.BIOMETRIC_WEAK or BiometricManager.Authenticators.DEVICE_CREDENTIAL,
        ) == BiometricManager.BIOMETRIC_SUCCESS

    val isEnabled: Boolean
        get() = settings.biometricLockEnabled && isAvailable

    fun setEnabled(activity: FragmentActivity, enabled: Boolean, onResult: (Boolean) -> Unit) {
        if (!enabled) {
            settings.biometricLockEnabled = false
            onResult(false)
            return
        }
        if (!isAvailable) {
            onResult(false)
            return
        }
        authenticate(
            activity = activity,
            title = "Enable app lock",
            subtitle = "Confirm your device authentication to require it when BEAST opens.",
            onSuccess = {
                settings.biometricLockEnabled = true
                onResult(true)
            },
            onFailure = { onResult(false) },
        )
    }

    fun authenticateIfEnabled(
        activity: FragmentActivity,
        onSuccess: () -> Unit,
        onFailure: () -> Unit,
    ) {
        if (!isEnabled) {
            onSuccess()
            return
        }
        authenticate(
            activity = activity,
            title = "Unlock BEAST",
            subtitle = "Device authentication is an additional local check only.",
            onSuccess = onSuccess,
            onFailure = onFailure,
        )
    }

    private fun authenticate(
        activity: FragmentActivity,
        title: String,
        subtitle: String,
        onSuccess: () -> Unit,
        onFailure: () -> Unit,
    ) {
        val executor = ContextCompat.getMainExecutor(activity)
        val callback = object : BiometricPrompt.AuthenticationCallback() {
            override fun onAuthenticationSucceeded(result: BiometricPrompt.AuthenticationResult) {
                onSuccess()
            }

            override fun onAuthenticationError(errorCode: Int, errString: CharSequence) {
                onFailure()
            }

            override fun onAuthenticationFailed() {
                // Permit the user to retry; the prompt remains active.
            }
        }
        BiometricPrompt(activity, executor, callback).authenticate(
            BiometricPrompt.PromptInfo.Builder()
                .setTitle(title)
                .setSubtitle(subtitle)
                .setAllowedAuthenticators(
                    BiometricManager.Authenticators.BIOMETRIC_WEAK or
                        BiometricManager.Authenticators.DEVICE_CREDENTIAL,
                )
                .build(),
        )
    }
}

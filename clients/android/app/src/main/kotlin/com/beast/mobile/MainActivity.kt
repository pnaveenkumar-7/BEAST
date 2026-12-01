package com.beast.mobile

import android.os.Bundle
import androidx.activity.compose.setContent
import androidx.fragment.app.FragmentActivity
import com.beast.mobile.core.AppContainer
import com.beast.mobile.ui.BeastApp

class MainActivity : FragmentActivity() {
    private val container: AppContainer
        get() = (application as BeastApplication).container

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            BeastApp(
                container = container,
                activity = this,
                onFinish = { finish() },
            )
        }
    }
}

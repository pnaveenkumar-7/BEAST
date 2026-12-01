package com.beast.mobile

import android.app.Application
import com.beast.mobile.core.AppContainer

class BeastApplication : Application() {
    lateinit var container: AppContainer
        private set

    override fun onCreate() {
        super.onCreate()
        container = AppContainer(this)
        container.sessionManager.restore()
    }
}

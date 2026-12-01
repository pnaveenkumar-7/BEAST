package com.beast.mobile.auth

import android.content.Context
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class AndroidTokenStoreTest {
    @Test
    fun tokenIsStoredEncryptedAndCanBeCleared() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val store = AndroidTokenStore(context)
        val marker = "unit-test-token-9f3c"

        store.save(marker)
        assertEquals(marker, store.load())

        val raw = context.getSharedPreferences("beast_secure_tokens", Context.MODE_PRIVATE)
        assertTrue(raw.all.values.none { it is String && it.contains(marker) })
        assertTrue(raw.all.keys.none { it.contains(marker) })

        store.clear()
        assertNull(store.load())
    }
}

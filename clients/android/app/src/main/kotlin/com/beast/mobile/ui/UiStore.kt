package com.beast.mobile.ui

import android.content.Context

/**
 * UI-owned preferences. Chat drafts stay local and keyed by conversation id; no token or
 * server credential is ever written here.
 */
interface UiStore {
    var theme: ThemeMode
    var textScale: Float
    fun loadDraft(conversationId: String): String
    fun saveDraft(conversationId: String, draft: String)

    /** Called when the server session ends so one owner's drafts are never shown to another. */
    fun clearDrafts() = Unit
}

class AndroidUiStore(context: Context) : UiStore {
    private val preferences = context.applicationContext.getSharedPreferences(
        "beast_ui_preferences",
        Context.MODE_PRIVATE,
    )

    override var theme: ThemeMode
        get() = runCatching { ThemeMode.valueOf(preferences.getString(KEY_THEME, "SYSTEM") ?: "SYSTEM") }
            .getOrDefault(ThemeMode.SYSTEM)
        set(value) = preferences.edit().putString(KEY_THEME, value.name).apply()

    override var textScale: Float
        get() = preferences.getFloat(KEY_TEXT_SCALE, 1f)
        set(value) = preferences.edit().putFloat(KEY_TEXT_SCALE, value.coerceIn(0.85f, 2f)).apply()

    override fun loadDraft(conversationId: String): String =
        preferences.getString(draftKey(conversationId), "").orEmpty()

    override fun saveDraft(conversationId: String, draft: String) {
        preferences.edit().putString(draftKey(conversationId), draft).apply()
    }

    override fun clearDrafts() {
        preferences.edit().apply {
            preferences.all.keys.filter { it.startsWith(DRAFT_PREFIX) }.forEach(::remove)
            apply()
        }
    }

    private fun draftKey(conversationId: String) = "$DRAFT_PREFIX$conversationId"

    private companion object {
        const val KEY_THEME = "theme_mode"
        const val KEY_TEXT_SCALE = "text_scale"
        const val DRAFT_PREFIX = "chat_draft:"
    }
}

/** Deterministic in-memory implementation used by local JVM tests. */
class InMemoryUiStore(
    initialTheme: ThemeMode = ThemeMode.SYSTEM,
    initialTextScale: Float = 1f,
) : UiStore {
    private val drafts = LinkedHashMap<String, String>()

    override var theme: ThemeMode = initialTheme
    override var textScale: Float = initialTextScale

    override fun loadDraft(conversationId: String): String = drafts[conversationId].orEmpty()

    override fun saveDraft(conversationId: String, draft: String) {
        if (draft.isEmpty()) drafts.remove(conversationId) else drafts[conversationId] = draft
    }

    override fun clearDrafts() = drafts.clear()
}

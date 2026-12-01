package com.beast.mobile.ui

import beast.shared.errors.ApiError
import beast.shared.errors.ErrorCode
import beast.shared.errors.SessionExpiredException
import com.beast.mobile.auth.AuthState
import com.beast.mobile.data.ChatStreamEvent
import com.beast.mobile.data.Conversation
import com.beast.mobile.notifications.FcmLifecycleState
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.UnconfinedTestDispatcher
import kotlinx.coroutines.test.runTest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

@OptIn(ExperimentalCoroutinesApi::class)
class BeastViewModelTest {

    private fun build(
        repository: FakeRepository = FakeRepository(),
        session: FakeSessionManager = FakeSessionManager(),
        connectivity: FakeConnectivity = FakeConnectivity(),
        permission: FakeNotificationPermission = FakeNotificationPermission(),
        store: UiStore = InMemoryUiStore(),
        dispatcher: CoroutineDispatcher = UnconfinedTestDispatcher(),
    ) = Triple(
        BeastViewModel(
            repository = repository,
            sessionManager = session,
            settings = FakeSettings(),
            connectivity = connectivity,
            requestLog = FakeRequestLog(),
            biometricLock = FakeBiometricLock(),
            notificationPermission = permission,
            fcmLifecycle = FakeFcmLifecycle(),
            uiStore = store,
            dispatcher = dispatcher,
        ),
        repository,
        session,
    ) to Pair(connectivity, permission)

    @Test
    fun `successful login sets signed-in session`() = runTest {
        val (vm, _, session) = build().first
        vm.signIn("owner", "not-a-real-password")
        assertEquals(AuthState.SIGNED_IN, session.state)
        assertEquals(false, vm.state.value.isLocked)
    }

    @Test
    fun `session expiry produces expired state and banner`() = runTest {
        val expired = SessionExpiredException(
            ApiError(401, ErrorCode.UNAUTHORIZED, "UNAUTHORIZED", "expired", null, emptyMap()),
        )
        val (vm, _, session) = build(repository = FakeRepository().apply { loginError = expired }).first
        vm.signIn("owner", "wrong")
        assertEquals(AuthState.EXPIRED, session.state)
        assertEquals(BannerState.AuthExpired, vm.state.value.banner)
        assertTrue(vm.state.value.message.orEmpty().contains("SESSION_EXPIRED"))
    }

    @Test
    fun `offline connectivity state produces reconnectable banner`() = runTest {
        val pair = build()
        val vm = pair.first.first
        val session = pair.first.third
        val connectivity = pair.second.first
        session.emit(AuthState.SIGNED_IN)
        connectivity.emit(beast.shared.connectivity.ConnectivityState.OFFLINE)
        assertEquals(BannerState.Offline, vm.state.value.banner)
        vm.retry()
        assertEquals(BannerState.None, vm.state.value.banner)
    }

    @Test
    fun `chat operation key is stable content hash and never carries the token`() = runTest {
        val repository = FakeRepository()
        val (vm, _, _) = build(repository = repository).first
        vm.selectConversation("c1")
        vm.onDraftChanged("c1", "please summarise")
        vm.sendMessage()

        val key = repository.capturedOperationKey.orEmpty()
        assertEquals(OperationKeys.chatSend("c1", "please summarise"), key)
        assertEquals(key, OperationKeys.chatSend("c1", "please summarise"))
        assertFalse(key.contains("test-token"))
        assertTrue(key.startsWith("chat.send:c1:"))
    }

    @Test
    fun `chat draft survives interrupted stream and clears after completion`() = runTest {
        val store = InMemoryUiStore()
        val repository = FakeRepository().apply {
            streamEvents = listOf(ChatStreamEvent.Interrupted("network lost"))
        }
        val (vm, _, _) = build(repository = repository, store = store).first
        vm.selectConversation("c1")
        vm.onDraftChanged("c1", "keep this draft")
        vm.sendMessage()

        assertTrue(vm.state.value.streamInterrupted)
        vm.cancelStream()
        assertEquals("keep this draft", vm.state.value.draft)
        assertEquals("keep this draft", store.loadDraft("c1"))
        assertEquals(1, repository.cancelCount)

        repository.streamEvents = listOf(ChatStreamEvent.Complete(sampleChatResult()))
        vm.retryStream()
        assertEquals("", vm.state.value.draft)
        assertFalse(vm.state.value.streamInterrupted)
        assertEquals("event-1", repository.capturedLastEventId.orEmpty())
    }

    @Test
    fun `non-streaming fallback reuses the same operation key`() = runTest {
        val repository = FakeRepository().apply {
            streamError = UnsupportedOperationException("SSE unsupported")
        }
        val (vm, _, _) = build(repository = repository).first
        vm.selectConversation("c1")
        vm.onDraftChanged("c1", "fallback text")
        vm.sendMessage()

        assertEquals(OperationKeys.chatSend("c1", "fallback text"), repository.capturedOperationKey)
        assertEquals("Sent without streaming", vm.state.value.streamStatus)
        assertEquals("", vm.state.value.draft)
    }

    @Test
    fun `control state renders pause and disabled categories with text labels`() {
        val rendering = ControlStateRenderer.render(
            sampleControl(paused = true, disabled = listOf("files.write", "files.delete")),
        )
        assertTrue(rendering.isPaused)
        assertEquals("Automation paused", rendering.pauseLabel)
        assertEquals("Disabled categories: files.delete, files.write", rendering.disabledSummary)
        assertTrue(rendering.updatedText.contains("owner-1"))
    }

    @Test
    fun `SSE session expiry clears owner data and drafts`() = runTest {
        val store = InMemoryUiStore()
        val repository = FakeRepository().apply {
            conversationList = listOf(Conversation("c1", "Owner-only chat", "", ""))
            streamEvents = listOf(ChatStreamEvent.SessionExpired)
        }
        val (vm, _, session) = build(repository = repository, store = store).first
        session.emit(AuthState.SIGNED_IN)
        vm.refreshConversations()
        vm.selectConversation("c1")
        vm.onDraftChanged("c1", "owner-only draft")
        assertTrue(vm.state.value.conversations.isNotEmpty())
        assertEquals("owner-only draft", store.loadDraft("c1"))

        vm.sendMessage()

        assertEquals(AuthState.EXPIRED, session.state)
        assertEquals(BannerState.AuthExpired, vm.state.value.banner)
        assertTrue(vm.state.value.conversations.isEmpty())
        assertTrue(vm.state.value.conversationDetail == null)
        assertEquals("", vm.state.value.draft)
        assertEquals("", store.loadDraft("c1"))
    }

    @Test
    fun `logout clears session even when server logout fails`() = runTest {
        val repository = FakeRepository().apply {
            logoutError = IllegalStateException("server unavailable")
        }
        val (vm, _, session) = build(repository = repository).first
        session.emit(AuthState.SIGNED_IN)
        vm.signOut()

        assertEquals(AuthState.SIGNED_OUT, session.state)
        assertEquals(1, repository.logoutCount)
        assertTrue(vm.state.value.message.orEmpty().contains("server logout failed"))
    }

    @Test
    fun `permission denial keeps app usable and blocks token registration`() = runTest {
        val permission = FakeNotificationPermission(needs = true, granted = false)
        val (vm, _, _) = build(permission = permission).first
        vm.refreshFcm()
        assertEquals(FcmLifecycleState.PERMISSION_REQUIRED, vm.state.value.fcmState)
        assertEquals(PushPermissionState.REQUIRED, vm.state.value.pushPermission)

        vm.onNotificationPermissionResult(false)
        assertEquals(PushPermissionState.DENIED, vm.state.value.pushPermission)
        assertTrue(vm.state.value.message.orEmpty().contains("remains fully usable"))

        vm.registerFcmToken("platform-token", "phone")
        assertTrue(vm.state.value.message.orEmpty().contains("Grant notification permission"))
    }
}

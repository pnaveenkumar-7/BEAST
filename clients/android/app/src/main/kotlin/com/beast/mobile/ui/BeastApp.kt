package com.beast.mobile.ui

import android.Manifest
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.DrawerValue
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalDrawerSheet
import androidx.compose.material3.ModalNavigationDrawer
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.rememberDrawerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.fragment.app.FragmentActivity
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.beast.mobile.auth.AuthState
import com.beast.mobile.core.AppContainer
import com.beast.mobile.ui.components.ConnectionBanner
import com.beast.mobile.ui.components.DataText
import com.beast.mobile.ui.components.PrimaryAction
import com.beast.mobile.ui.components.SectionCard
import com.beast.mobile.ui.components.SmallAction
import com.beast.mobile.ui.screens.AuditScreen
import com.beast.mobile.ui.screens.AlertsScreen
import com.beast.mobile.ui.screens.ChatScreen
import com.beast.mobile.ui.screens.DiagnosticsScreen
import com.beast.mobile.ui.screens.DevicesScreen
import com.beast.mobile.ui.screens.EmergencyScreen
import com.beast.mobile.ui.screens.OverviewScreen
import com.beast.mobile.ui.screens.SessionsScreen
import com.beast.mobile.ui.screens.SettingsScreen
import com.beast.mobile.ui.screens.SignInScreen
import com.beast.mobile.ui.screens.TasksScreen
import kotlinx.coroutines.launch

private val TOP_LEVEL = listOf(
    AppRoute.OVERVIEW,
    AppRoute.CHAT,
    AppRoute.DEVICES,
    AppRoute.TASKS,
    AppRoute.ALERTS,
)

private val SECONDARY = listOf(
    AppRoute.EMERGENCY,
    AppRoute.DIAGNOSTICS,
    AppRoute.SESSIONS,
    AppRoute.AUDIT,
    AppRoute.SETTINGS,
)

/**
 * Compose root used by MainActivity. Only UI state is held here; AppContainer owns all
 * platform services and remains the single place where the API client is invalidated.
 */
@Composable
fun BeastApp(
    container: AppContainer,
    activity: FragmentActivity,
    onFinish: () -> Unit,
) {
    val viewModel = remember {
        BeastViewModel(
            repository = RepositoryAdapter(container.repository),
            sessionManager = AndroidSessionManagerAdapter(container.sessionManager),
            settings = AndroidSettingsAdapter(container.settings),
            connectivity = AndroidConnectivityAdapter(container.connectivity),
            requestLog = AndroidRequestLogAdapter(container.requestLog),
            biometricLock = AndroidBiometricAdapter(container.biometricLock),
            notificationPermission = AndroidNotificationPermissionAdapter(container.notificationPermission),
            fcmLifecycle = AndroidFcmLifecycleAdapter(container.fcmLifecycle),
            uiStore = AndroidUiStore(activity.applicationContext),
            onChangeBaseUrl = container::setBaseUrl,
        )
    }
    DisposableEffect(viewModel) { onDispose { viewModel.close() } }
    LaunchedEffect(viewModel) { viewModel.start() }

    val state by viewModel.state.collectAsStateWithLifecycle()
    BeastTheme(themeMode = state.theme, textScale = state.textScale) {
        val permissionLauncher = rememberLauncherForActivityResult(
            ActivityResultContracts.RequestPermission(),
        ) { granted -> viewModel.onNotificationPermissionResult(granted) }
        val requestPushPermission = {
            if (container.notificationPermission.permission.isBlank()) {
                viewModel.onNotificationPermissionResult(true)
            } else {
                permissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
            }
        }

        LaunchedEffect(state.auth, state.isLocked) {
            if (state.auth == AuthState.SIGNED_IN && state.isLocked) viewModel.unlock(activity)
        }

        when {
            state.gate.hasUnsupportedExplanation -> UnsupportedScreen(
                state = state,
                actions = viewModel,
                onFinish = onFinish,
            )
            state.auth == AuthState.SIGNED_IN && state.isLocked -> LockedScreen(onUnlock = { viewModel.unlock(activity) })
            state.auth != AuthState.SIGNED_IN -> SignInScreen(state = state, actions = viewModel)
            else -> AppShell(
                state = state,
                actions = viewModel,
                activity = activity,
                onRequestPushPermission = requestPushPermission,
            )
        }
    }
}

/** Public so instrumented tests can verify touch targets and labels in isolation. */
@Composable
fun BeastBottomBar(state: R1UiState, actions: UiActions, modifier: Modifier = Modifier) {
    NavigationBar(modifier = modifier.testTag(UiTestTags.BOTTOM_NAV)) {
        TOP_LEVEL.forEach { route ->
            NavigationBarItem(
                selected = state.route == route,
                onClick = { actions.navigate(route) },
                icon = { Text(if (state.route == route) "●" else "○") },
                label = { Text(route.label) },
                modifier = Modifier
                    .heightIn(min = BeastTokens.MinTouchTarget)
                    .testTag(UiTestTags.bottomNav(route)),
            )
        }
    }
}

@Composable
private fun UnsupportedScreen(state: R1UiState, actions: UiActions, onFinish: () -> Unit) {
    val explanations = state.gate.result?.explanations.orEmpty()
    Column(
        Modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(BeastTokens.Md)
            .testTag(UiTestTags.UNSUPPORTED),
        verticalArrangement = Arrangement.spacedBy(BeastTokens.Sm),
    ) {
        Text("Unsupported server version or capabilities", style = MaterialTheme.typography.titleLarge)
        SectionCard(title = "Why features are hidden") {
            DataText("Server API version: ${state.gate.apiVersion.ifBlank { "unknown" }}")
            DataText("Server build: ${state.gate.serverVersion.ifBlank { "unknown" }}")
            explanations.forEach { explanation -> DataText("• $explanation") }
            DataText("This client expects API major version ${CapabilityUiGate.EXPECTED_MAJOR}. The server remains authoritative; no feature is exposed without its reported capability.")
        }
        PrimaryAction("Sign out", actions::signOut)
        SmallAction("Exit", onFinish)
    }
}

@Composable
private fun LockedScreen(onUnlock: () -> Unit) {
    Column(
        Modifier.fillMaxSize().padding(BeastTokens.Md),
        verticalArrangement = Arrangement.spacedBy(BeastTokens.Sm),
    ) {
        Text("Unlock BEAST", style = MaterialTheme.typography.titleLarge)
        DataText("Device authentication is an additional local check only; the server session remains authoritative.")
        PrimaryAction("Unlock", onUnlock)
    }
}

@Composable
private fun AppShell(
    state: R1UiState,
    actions: UiActions,
    activity: FragmentActivity,
    onRequestPushPermission: () -> Unit,
) {
    val drawerState = rememberDrawerState(DrawerValue.Closed)
    val scope = rememberCoroutineScope()
    ModalNavigationDrawer(
        drawerState = drawerState,
        drawerContent = {
            ModalDrawerSheet {
                Column(
                    Modifier
                        .fillMaxSize()
                        .verticalScroll(rememberScrollState())
                        .testTag(UiTestTags.DRAWER),
                    verticalArrangement = Arrangement.spacedBy(BeastTokens.Sm),
                    horizontalAlignment = Alignment.Start,
                ) {
                    Text("More", style = MaterialTheme.typography.titleMedium, modifier = Modifier.padding(BeastTokens.Md))
                    SECONDARY.forEach { route ->
                        Text(
                            route.label,
                            style = MaterialTheme.typography.bodyLarge,
                            modifier = Modifier
                                .fillMaxWidth()
                                .heightIn(min = BeastTokens.MinTouchTarget)
                                .padding(horizontal = BeastTokens.Md)
                                .clickable {
                                    actions.navigate(route)
                                    scope.launch { drawerState.close() }
                                }
                                .testTag(UiTestTags.drawer(route)),
                        )
                    }
                }
            }
        },
    ) {
        Scaffold(
            modifier = Modifier.testTag(UiTestTags.APP_SHELL),
            topBar = {
                TopAppBar(
                    title = { Text("BEAST · ${state.route.label}") },
                    navigationIcon = {
                        SmallAction("Menu", { scope.launch { drawerState.open() } }, tag = UiTestTags.DRAWER + "_button")
                    },
                    actions = {
                        SmallAction("Sign out", actions::signOut, tag = UiTestTags.SIGN_OUT)
                    },
                )
            },
            bottomBar = { BeastBottomBar(state = state, actions = actions) },
        ) { padding ->
            Column(
                Modifier
                    .fillMaxSize()
                    .padding(padding)
                    .padding(horizontal = BeastTokens.Sm),
                verticalArrangement = Arrangement.spacedBy(BeastTokens.Sm),
            ) {
                ConnectionBanner(state.banner, actions::retry)
                when (state.route) {
                    AppRoute.OVERVIEW -> OverviewScreen(state, actions)
                    AppRoute.CHAT -> ChatScreen(state, actions)
                    AppRoute.DEVICES -> DevicesScreen(state, actions)
                    AppRoute.TASKS -> TasksScreen(state, actions)
                    AppRoute.ALERTS -> AlertsScreen(state, actions, onRequestPushPermission)
                    AppRoute.EMERGENCY -> EmergencyScreen(state, actions)
                    AppRoute.DIAGNOSTICS -> DiagnosticsScreen(state, actions)
                    AppRoute.SESSIONS -> SessionsScreen(state, actions)
                    AppRoute.AUDIT -> AuditScreen(state, actions)
                    AppRoute.SETTINGS -> SettingsScreen(state, actions, activity, onRequestPushPermission)
                }
            }
        }
    }
}

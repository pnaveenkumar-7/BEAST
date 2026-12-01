package com.beast.mobile.ui

import androidx.compose.ui.test.assertHeightIsAtLeast
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertTextContains
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.unit.dp
import com.beast.mobile.data.ApprovalView
import com.beast.mobile.data.TaskDetail
import com.beast.mobile.ui.screens.SignInScreen
import com.beast.mobile.ui.screens.TasksScreen
import org.junit.Rule
import org.junit.Test

class UiAccessibilityTest {
    @get:Rule
    val composeRule = createComposeRule()

    private object NoopActions : UiActions

    @Test
    fun signInControlsHaveAtLeast48dpTargetsAndLabels() {
        composeRule.setContent {
            BeastTheme {
                SignInScreen(state = R1UiState(baseUrlDraft = "https://beast.example"), actions = NoopActions)
            }
        }

        composeRule.onNodeWithTag(UiTestTags.USERNAME)
            .assertIsDisplayed()
            .assertHeightIsAtLeast(48.dp)
        composeRule.onNodeWithContentDescription("Username").assertIsDisplayed()

        composeRule.onNodeWithTag(UiTestTags.PASSWORD)
            .assertIsDisplayed()
            .assertHeightIsAtLeast(48.dp)
        composeRule.onNodeWithContentDescription("Password").assertIsDisplayed()

        composeRule.onNodeWithTag(UiTestTags.SIGN_IN_SUBMIT)
            .assertIsDisplayed()
            .assertHeightIsAtLeast(48.dp)
        composeRule.onNodeWithContentDescription("Sign in").assertIsDisplayed()

        composeRule.onNodeWithTag(UiTestTags.SIGN_IN).assertIsDisplayed()
    }

    @Test
    fun bottomNavItemsHaveAtLeast48dpTargetsAndTextLabels() {
        composeRule.setContent {
            BeastTheme { BeastBottomBar(state = R1UiState(route = AppRoute.OVERVIEW), actions = NoopActions) }
        }
        AppRoute.entries.filter { it.topLevel }.forEach { route ->
            composeRule.onNodeWithTag(UiTestTags.bottomNav(route))
                .assertIsDisplayed()
                .assertHeightIsAtLeast(48.dp)
            onNodeWithTextInBottomNav(route.label)
        }
    }

    private fun onNodeWithTextInBottomNav(label: String) {
        composeRule.onNodeWithTag(UiTestTags.BOTTOM_NAV).assertIsDisplayed()
        composeRule.onNodeWithText(label).assertIsDisplayed()
    }

    @Test
    fun offlineBannerIsVisibleWithExplicitText() {
        composeRule.setContent {
            BeastTheme {
                com.beast.mobile.ui.components.ConnectionBanner(state = BannerState.Offline, onRetry = {})
            }
        }
        composeRule.onNodeWithTag(UiTestTags.OFFLINE_BANNER).assertIsDisplayed()
        composeRule.onNodeWithText("OFFLINE", substring = true).assertIsDisplayed()
    }

    @Test
    fun taskDetailDisplaysExactPlanHash() {
        val detail = TaskDetail(
            id = "task-42",
            targetDeviceId = "device-7",
            status = "AWAITING_APPROVAL",
            risk = "SENSITIVE_CHANGE",
            requiresApproval = true,
            planHash = "plan-hash-abc123",
            createdAt = "2026-11-30T09:00:00Z",
            updatedAt = "2026-11-30T09:05:00Z",
            requestText = "test request",
            plan = "{\"step\":1}",
            result = null,
            steps = emptyList(),
            approvals = listOf(
                ApprovalView("approval-1", "pending", "plan-hash-abc123", "owner-1", "2026-11-30T09:10:00Z", null),
            ),
        )
        composeRule.setContent {
            BeastTheme {
                TasksScreen(state = R1UiState(route = AppRoute.TASKS, taskDetail = detail), actions = NoopActions)
            }
        }
        composeRule.onNodeWithTag(UiTestTags.TASK_PLAN_HASH)
            .assertIsDisplayed()
            .assertTextContains("plan-hash-abc123", substring = true)
    }
}

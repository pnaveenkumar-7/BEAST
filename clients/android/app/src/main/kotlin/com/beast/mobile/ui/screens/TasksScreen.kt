package com.beast.mobile.ui.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import com.beast.mobile.ui.BeastTokens
import com.beast.mobile.ui.R1UiState
import com.beast.mobile.ui.TaskControls
import com.beast.mobile.ui.UiActions
import com.beast.mobile.ui.UiTestTags
import com.beast.mobile.ui.components.DataText
import com.beast.mobile.ui.components.EmptyOrError
import com.beast.mobile.ui.components.KeyValue
import com.beast.mobile.ui.components.SectionCard
import com.beast.mobile.ui.components.SmallAction
import com.beast.mobile.ui.components.StatusLabel
import com.beast.mobile.ui.components.StatusTone

@Composable
fun TasksScreen(state: R1UiState, actions: UiActions, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier.fillMaxSize().verticalScroll(rememberScrollState()),
        verticalArrangement = Arrangement.spacedBy(BeastTokens.Sm),
    ) {
        Text("Tasks", style = MaterialTheme.typography.titleLarge)

        SectionCard(title = "All server statuses") {
            if (state.tasks.isEmpty()) {
                EmptyOrError(state.message, "No tasks reported.")
            } else {
                state.tasks.forEach { task ->
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .heightIn(min = BeastTokens.MinTouchTarget)
                            .clickable { actions.selectTask(task.id) },
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(Modifier.weight(1f)) {
                            DataText("${task.id} — ${task.status}")
                            StatusLabel(task.risk, StatusTone.NEUTRAL)
                        }
                    }
                }
            }
        }

        if (state.taskErrorCode != null) {
            StatusLabel(
                text = "⛔ Server code: ${state.taskErrorCode}",
                tone = StatusTone.BAD,
                modifier = Modifier.testTag(UiTestTags.TASK_ERROR_CODE),
            )
        }

        val task = state.taskDetail
        if (task == null) {
            EmptyOrError(null, "Select a task to see its exact plan, approvals and result.")
            return@Column
        }

        SectionCard(title = "Task ${task.id}") {
            DataText(
                "Plan hash: ${task.planHash}",
                modifier = Modifier.fillMaxWidth().testTag(UiTestTags.TASK_PLAN_HASH),
            )
            KeyValue("Status", task.status)
            KeyValue("Risk", task.risk)
            KeyValue("Target device", task.targetDeviceId)
            KeyValue("Requires approval", task.requiresApproval.toString())
            KeyValue("Created", task.createdAt)
            KeyValue("Updated", task.updatedAt)
            KeyValue("Request", task.requestText)
        }

        SectionCard(title = "Exact steps") {
            if (task.steps.isEmpty()) {
                EmptyOrError(null, "No steps reported.")
            } else {
                task.steps.forEach { step ->
                    DataText("${step.stepNo}. ${step.toolName} — ${step.status} — ${step.result ?: "no result yet"}")
                }
            }
        }

        SectionCard(title = "Approval history") {
            if (task.approvals.isEmpty()) {
                EmptyOrError(null, "No approvals recorded.")
            } else {
                task.approvals.forEach { approval ->
                    Column(Modifier.padding(vertical = BeastTokens.Xs)) {
                        DataText("${approval.decision} by ${approval.approverId}")
                        KeyValue("Plan hash (approved)", approval.planHash)
                        KeyValue("Decided", approval.decidedAt)
                        KeyValue("Expires", approval.expiresAt)
                        KeyValue("Approval id", approval.id)
                    }
                }
            }
        }

        SectionCard(title = "Result") {
            DataText(task.result ?: "No result recorded yet.")
        }

        SectionCard(title = "Controls") {
            DataText("Controls follow server-reported state; the server may still reject an action.")
            Row(horizontalArrangement = Arrangement.spacedBy(BeastTokens.Sm)) {
                if (TaskControls.canApprove(task.status)) {
                    SmallAction("Approve", { actions.approveTask(task.id) }, tag = UiTestTags.TASK_APPROVE)
                    SmallAction("Reject", { actions.rejectTask(task.id) }, tag = UiTestTags.TASK_REJECT)
                }
                if (TaskControls.canCancel(task.status)) {
                    SmallAction("Cancel task", { actions.cancelTask(task.id) }, tag = UiTestTags.TASK_CANCEL)
                }
                if (TaskControls.canReconcile(task.status)) {
                    SmallAction("Reconcile", { actions.reconcileTask(task.id) }, tag = UiTestTags.TASK_RECONCILE)
                }
            }
        }
    }
}

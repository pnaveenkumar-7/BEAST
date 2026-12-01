package com.beast.mobile.ui.components

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import com.beast.mobile.data.PlanView
import com.beast.mobile.ui.BeastTokens
import com.beast.mobile.ui.UiTestTags

/**
 * Displays the server-supplied proposal verbatim. Text is data only and is never executed,
 * parsed as instructions, or used to grant approval.
 */
@Composable
fun ProposalCard(
    proposalMessage: String,
    plan: PlanView?,
    previewOperations: List<String>,
    warnings: List<String>,
    modifier: Modifier = Modifier,
) {
    SectionCard(
        title = "Proposal — exact server plan",
        modifier = modifier.testTag(UiTestTags.PROPOSAL_CARD),
    ) {
        Column(verticalArrangement = Arrangement.spacedBy(BeastTokens.Xs)) {
            DataText(proposalMessage)
            if (plan == null) {
                StatusLabel("No structured plan was returned for this response.", StatusTone.NEUTRAL)
            } else {
                DataText(
                    "Target device: ${plan.targetDeviceId}",
                    modifier = Modifier.fillMaxWidth().testTag(UiTestTags.PROPOSAL_TARGET),
                )
                DataText(
                    "Risk: ${plan.risk}",
                    modifier = Modifier.fillMaxWidth().testTag(UiTestTags.PROPOSAL_RISK),
                )
                KeyValue("Requires approval", plan.requiresApproval.toString())
                KeyValue("Plan version", plan.planVersion?.toString())
                Text("Steps (exact):")
                plan.steps.forEachIndexed { index, step ->
                    DataText(
                        "${index + 1}. ${step.tool} — ${step.arguments}",
                        modifier = Modifier
                            .fillMaxWidth()
                            .testTag(UiTestTags.PROPOSAL_STEP),
                    )
                }
            }
            if (previewOperations.isNotEmpty()) {
                Text("Preview operations (data only):")
                previewOperations.forEach { operation ->
                    DataText(operation, modifier = Modifier.testTag(UiTestTags.PROPOSAL_PREVIEW))
                }
            }
            warnings.forEach { warning -> HazardText(warning) }
        }
    }
}

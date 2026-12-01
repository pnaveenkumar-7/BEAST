package com.beast.mobile.data

import beast.shared.util.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ChatResultParsingTest {
    @Test
    fun parsesChatResultProposalPlanAndPreviewOperations() {
        val json = """
            {
              "user_message": {"id":"u-1","role":"user","content":"Read it","model":null,"created_at":"2026-01-01T00:00:00Z"},
              "assistant_message": {"id":"a-1","role":"assistant","content":"Done","model":"local","created_at":"2026-01-01T00:00:01Z"},
              "proposal": {
                "message": "I can read that file.",
                "plan": {
                  "target_device_id": "dev-1",
                  "steps": [
                    {"tool":"files.read","arguments":{"path":"/tmp/a.txt","limit":2}}
                  ],
                  "risk": "READ_ONLY",
                  "requires_approval": false,
                  "plan_version": 3
                },
                "preview_operations": [
                  {"action":"read","destination":"/tmp/a.txt"},
                  "already rendered"
                ],
                "warnings": ["No writes will be made"]
              }
            }
        """.trimIndent()

        val result = parseChatResponse(Json.parse(json))

        assertEquals("u-1", result.userMessage.id)
        assertEquals("user", result.userMessage.role)
        assertNull(result.userMessage.model)
        assertEquals("a-1", result.assistantMessage.id)
        assertEquals("local", result.assistantMessage.model)
        assertEquals("I can read that file.", result.proposalMessage)
        assertEquals(listOf("No writes will be made"), result.warnings)
        assertEquals("already rendered", result.previewOperations[1])

        val plan = requireNotNull(result.plan)
        assertEquals("dev-1", plan.targetDeviceId)
        assertEquals("READ_ONLY", plan.risk)
        assertFalse(plan.requiresApproval)
        assertEquals(3, plan.planVersion)
        assertEquals(1, plan.steps.size)
        assertEquals("files.read", plan.steps[0].tool)
        assertTrue(plan.steps[0].arguments.contains("\"path\": \"/tmp/a.txt\""))
        assertTrue(plan.steps[0].arguments.contains("\n"))
        assertTrue(result.previewOperations[0].contains("\"action\": \"read\""))
    }

    @Test
    fun handlesChatResponseWithNoPlan() {
        val json = """
            {
              "user_message": {"id":"u-2","role":"user","content":"Hello","model":null,"created_at":"t1"},
              "assistant_message": {"id":"a-2","role":"assistant","content":"Hi","model":null,"created_at":"t2"},
              "proposal": {"message":"Just chatting","warnings":[]}
            }
        """.trimIndent()

        val result = parseChatResponse(Json.parse(json))

        assertNull(result.plan)
        assertTrue(result.previewOperations.isEmpty())
        assertTrue(result.warnings.isEmpty())
        assertEquals("Just chatting", result.proposalMessage)
    }
}

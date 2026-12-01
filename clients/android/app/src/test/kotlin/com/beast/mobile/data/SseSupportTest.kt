package com.beast.mobile.data

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class SseSupportTest {
    @Test
    fun parsesFrameWithCommentsAndMultipleDataLines() {
        val frame = parseSseFrame(
            listOf(
                ": heartbeat",
                "id: key-1",
                "event: status",
                "data: {\"state\":\"accepted\",",
                "data: \"correlation_id\":\"c-1\"}",
                "x-unknown: ignored",
            ),
        )

        assertNotNull(frame)
        assertEquals("key-1", frame!!.id)
        assertEquals("status", frame.event)
        assertEquals(
            "{\"state\":\"accepted\",\n\"correlation_id\":\"c-1\"}",
            frame.data,
        )
    }

    @Test
    fun ignoresFramesWithoutADataLine() {
        assertNull(parseSseFrame(listOf("event: ping", "id: key-2")))
        assertNull(parseSseFrame(emptyList()))
    }

    @Test
    fun mapsStatusAndDeltaFramesToStreamEvents() {
        val statusFrame = parseSseFrame(
            listOf(
                "id: key-3",
                "event: status",
                "data: {\"state\":\"accepted\",\"correlation_id\":\"c-3\",\"idempotency_key\":\"key-3\"}",
            ),
        )!!
        val status = chatEventFromFrame(statusFrame)
        assertTrue(status is ChatStreamEvent.Status)
        status as ChatStreamEvent.Status
        assertEquals("accepted", status.state)
        assertEquals("c-3", status.correlationId)
        assertEquals("key-3", status.idempotencyKey)

        val deltaFrame = parseSseFrame(
            listOf("event: delta", "data:{\"index\":2,\"content\":\"partial\"}"),
        )!!
        val delta = chatEventFromFrame(deltaFrame)
        assertTrue(delta is ChatStreamEvent.Delta)
        delta as ChatStreamEvent.Delta
        assertEquals(2, delta.index)
        assertEquals("partial", delta.content)
    }

    @Test
    fun unknownEventIsIgnored() {
        val frame = parseSseFrame(listOf("event: heartbeat", "data: {\"x\":1}"))!!
        assertNull(chatEventFromFrame(frame))
    }
}

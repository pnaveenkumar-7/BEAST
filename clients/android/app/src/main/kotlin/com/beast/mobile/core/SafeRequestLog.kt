package com.beast.mobile.core

import beast.shared.api.RequestEvent
import java.util.ArrayDeque

/** Bounded diagnostics log. Shared request events contain no headers, bodies or token material. */
class SafeRequestLog(private val capacity: Int = 100) {
    private val events = ArrayDeque<RequestEvent>()

    @Synchronized
    fun add(event: RequestEvent) {
        events.addLast(event)
        while (events.size > capacity) events.removeFirst()
    }

    @Synchronized
    fun recent(): List<RequestEvent> = events.toList()

    @Synchronized
    fun clear() = events.clear()
}

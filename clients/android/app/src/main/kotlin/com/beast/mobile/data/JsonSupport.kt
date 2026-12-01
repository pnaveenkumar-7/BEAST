package com.beast.mobile.data

import beast.shared.util.Json

/**
 * JSON helpers for the Android data layer. Parsing always goes through the shared
 * dependency-free [Json] reader; rendering is a small pretty-printer over the same
 * Map/List/scalar shape so nested server payloads can be shown as text without
 * turning mutable JSON into authoritative client state.
 */
object JsonSupport {
    fun obj(value: Any?): Map<String, Any?> = Json.obj(value)

    fun array(value: Any?): List<Any?> = Json.array(value)

    fun parseObject(text: String?): Map<String, Any?> = obj(Json.parseOrNull(text))

    fun parseArray(text: String?): List<Any?> = array(Json.parseOrNull(text))

    fun string(source: Map<String, Any?>, key: String): String? = Json.string(source[key])

    fun bool(source: Map<String, Any?>, key: String): Boolean = Json.bool(source[key]) ?: false

    fun int(source: Map<String, Any?>, key: String): Int = Json.int(source[key]) ?: 0

    fun intOrNull(source: Map<String, Any?>, key: String): Int? = Json.int(source[key])

    fun strings(value: Any?): List<String> = array(value).mapNotNull { Json.string(it) }

    /** Renders a parsed JSON value as indented JSON text. */
    fun pretty(value: Any?): String {
        val out = StringBuilder()
        appendPretty(value, 0, out)
        return out.toString()
    }

    /** Parses text with the shared reader and renders it again as indented JSON text. */
    fun prettyJson(text: String?): String = pretty(Json.parseOrNull(text))

    /** Renders scalar values unchanged and complex values as indented JSON text. */
    fun text(value: Any?): String = when (value) {
        is String -> value
        is Number, is Boolean -> value.toString()
        else -> pretty(value)
    }

    /** Builds a request body from already-encoded JSON values. */
    fun rawObject(fields: List<Pair<String, String>>): String = fields.joinToString(
        separator = ",",
        prefix = "{",
        postfix = "}",
    ) { (name, encodedValue) -> "${quote(name)}:$encodedValue" }

    fun rawObject(vararg fields: Pair<String, String>): String = rawObject(fields.toList())

    /** Encodes a string as a JSON string literal for request bodies. */
    fun quote(value: String): String {
        val out = StringBuilder(value.length + 2).append('"')
        for (char in value) {
            when (char) {
                '"' -> out.append("\\\"")
                '\\' -> out.append("\\\\")
                '\b' -> out.append("\\b")
                '\u000C' -> out.append("\\f")
                '\n' -> out.append("\\n")
                '\r' -> out.append("\\r")
                '\t' -> out.append("\\t")
                else -> if (char.code < 0x20) {
                    out.append("\\u")
                    out.append(char.code.toString(16).padStart(4, '0'))
                } else {
                    out.append(char)
                }
            }
        }
        return out.append('"').toString()
    }

    private fun appendPretty(value: Any?, depth: Int, out: StringBuilder) {
        when (value) {
            null -> out.append("null")
            is String -> out.append(quote(value))
            is Boolean, is Number -> out.append(value.toString())
            is Map<*, *> -> appendObject(value, depth, out)
            is Iterable<*> -> appendArray(value, depth, out)
            else -> out.append(quote(value.toString()))
        }
    }

    private fun appendObject(value: Map<*, *>, depth: Int, out: StringBuilder) {
        if (value.isEmpty()) {
            out.append("{}")
            return
        }
        out.append("{\n")
        val entries = value.entries.toList()
        entries.forEachIndexed { index, entry ->
            out.append(indent(depth + 1))
            out.append(quote(entry.key?.toString().orEmpty()))
            out.append(": ")
            appendPretty(entry.value, depth + 1, out)
            if (index != entries.lastIndex) out.append(',')
            out.append('\n')
        }
        out.append(indent(depth))
        out.append('}')
    }

    private fun appendArray(value: Iterable<*>, depth: Int, out: StringBuilder) {
        val items = value.toList()
        if (items.isEmpty()) {
            out.append("[]")
            return
        }
        out.append("[\n")
        items.forEachIndexed { index, item ->
            out.append(indent(depth + 1))
            appendPretty(item, depth + 1, out)
            if (index != items.lastIndex) out.append(',')
            out.append('\n')
        }
        out.append(indent(depth))
        out.append(']')
    }

    private fun indent(depth: Int): String = "  ".repeat(depth)
}

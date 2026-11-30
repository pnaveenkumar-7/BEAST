package beast.shared.util

/**
 * Small dependency-free JSON reader for shared client inputs and backend error bodies.
 *
 * The shared module deliberately avoids a platform JSON stack: these values are local
 * configuration/errors only, and the server remains authoritative for all domain state.
 */
object Json {
    fun parse(text: String): Any? = Parser(text).parseDocument()

    fun parseOrNull(text: String?): Any? {
        if (text.isNullOrBlank()) return null
        return try {
            parse(text)
        } catch (_: JsonParseException) {
            null
        }
    }

    fun obj(value: Any?): Map<String, Any?> {
        @Suppress("UNCHECKED_CAST")
        return value as? Map<String, Any?> ?: emptyMap()
    }

    fun array(value: Any?): List<Any?> {
        @Suppress("UNCHECKED_CAST")
        return value as? List<Any?> ?: emptyList()
    }

    fun string(value: Any?): String? = value as? String

    fun int(value: Any?): Int? = value as? Int

    fun bool(value: Any?): Boolean? = value as? Boolean
}

class JsonParseException(message: String) : IllegalArgumentException(message)

private class Parser(private val text: String) {
    private var position = 0

    fun parseDocument(): Any? {
        val value = parseValue()
        skipWhitespace()
        if (position != text.length) fail("Trailing content at offset $position")
        return value
    }

    private fun parseValue(): Any? {
        skipWhitespace()
        if (position >= text.length) fail("Unexpected end of input")
        return when (text[position]) {
            '{' -> parseObject()
            '[' -> parseArray()
            '"' -> parseString()
            't' -> parseLiteral("true", true)
            'f' -> parseLiteral("false", false)
            'n' -> parseLiteral("null", null)
            '-', in '0'..'9' -> parseNumber()
            else -> fail("Unexpected character '${text[position]}' at offset $position")
        }
    }

    private fun parseObject(): Map<String, Any?> {
        expect('{')
        val result = LinkedHashMap<String, Any?>()
        skipWhitespace()
        if (consume('}')) return result
        while (true) {
            skipWhitespace()
            if (position >= text.length || text[position] != '"') fail("Expected object key at offset $position")
            val key = parseString()
            skipWhitespace()
            expect(':')
            result[key] = parseValue()
            skipWhitespace()
            if (consume('}')) return result
            expect(',')
        }
    }

    private fun parseArray(): List<Any?> {
        expect('[')
        val result = ArrayList<Any?>()
        skipWhitespace()
        if (consume(']')) return result
        while (true) {
            result += parseValue()
            skipWhitespace()
            if (consume(']')) return result
            expect(',')
        }
    }

    private fun parseString(): String {
        expect('"')
        val builder = StringBuilder()
        while (position < text.length) {
            val char = text[position++]
            when (char) {
                '"' -> return builder.toString()
                '\\' -> {
                    if (position >= text.length) fail("Unterminated escape sequence")
                    when (val escaped = text[position++]) {
                        '"', '\\', '/' -> builder.append(escaped)
                        'b' -> builder.append('\b')
                        'f' -> builder.append('\u000C')
                        'n' -> builder.append('\n')
                        'r' -> builder.append('\r')
                        't' -> builder.append('\t')
                        'u' -> {
                            if (position + 4 > text.length) fail("Incomplete unicode escape")
                            val hex = text.substring(position, position + 4)
                            val code = hex.toIntOrNull(16) ?: fail("Invalid unicode escape '$hex'")
                            builder.append(code.toChar())
                            position += 4
                        }
                        else -> fail("Invalid escape '\\$escaped'")
                    }
                }
                else -> builder.append(char)
            }
        }
        fail("Unterminated string")
    }

    private fun parseNumber(): Any {
        val start = position
        while (position < text.length && text[position] in "-+0123456789.eE") position++
        val token = text.substring(start, position)
        return token.toIntOrNull()
            ?: token.toLongOrNull()
            ?: token.toDoubleOrNull()
            ?: fail("Invalid number '$token'")
    }

    private fun parseLiteral(literal: String, value: Any?): Any? {
        if (!text.regionMatches(position, literal, 0, literal.length)) fail("Invalid literal at offset $position")
        position += literal.length
        return value
    }

    private fun skipWhitespace() {
        while (position < text.length && text[position].isWhitespace()) position++
    }

    private fun consume(char: Char): Boolean {
        skipWhitespace()
        return if (position < text.length && text[position] == char) {
            position++
            true
        } else {
            false
        }
    }

    private fun expect(char: Char) {
        if (!consume(char)) fail("Expected '$char' at offset $position")
    }

    private fun fail(message: String): Nothing = throw JsonParseException(message)
}

package com.beast.mobile.data

import beast.shared.util.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class JsonSupportTest {
    @Test
    fun parsesObjectsAndArraysWithSharedReader() {
        val root = JsonSupport.parseObject(
            """{"ok":true,"count":2,"items":["a","b"],"nested":{"x":1}}""",
        )

        assertTrue(JsonSupport.bool(root, "ok"))
        assertEquals(2, JsonSupport.int(root, "count"))
        assertEquals(listOf("a", "b"), JsonSupport.strings(root["items"]))
        assertEquals(1, JsonSupport.int(JsonSupport.obj(root["nested"]), "x"))
        assertEquals(emptyList<String>(), JsonSupport.strings(root["missing"]))
    }

    @Test
    fun parsesTopLevelArraysAndReturnsEmptyObjectsForInvalidText() {
        assertEquals(listOf("one", "two"), JsonSupport.parseArray("""["one","two"]"""))
        assertTrue(JsonSupport.parseObject("not json").isEmpty())
        assertTrue(JsonSupport.array(42).isEmpty())
    }

    @Test
    fun rendersNestedJsonAsIndentedText() {
        val value = Json.parse("""{"a":1,"b":{"c":[true,null,"x"]}}""")
        val expected = """
            {
              "a": 1,
              "b": {
                "c": [
                  true,
                  null,
                  "x"
                ]
              }
            }
        """.trimIndent()

        assertEquals(expected, JsonSupport.pretty(value))
        assertEquals(
            expected,
            JsonSupport.prettyJson("""{"a":1,"b":{"c":[true,null,"x"]}}"""),
        )
    }

    @Test
    fun encodesStringsAndBuildsRawRequestBodies() {
        assertEquals("\"a\\\"b\\nc\"", JsonSupport.quote("a\"b\nc"))
        assertEquals(
            """{"username":"owner","count":2}""",
            JsonSupport.rawObject(
                "username" to JsonSupport.quote("owner"),
                "count" to "2",
            ),
        )
    }
}

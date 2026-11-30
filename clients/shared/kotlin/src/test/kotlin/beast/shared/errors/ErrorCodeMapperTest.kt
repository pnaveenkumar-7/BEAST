package beast.shared.errors

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull

class ErrorCodeMapperTest {
    @Test
    fun `details code wins over top level code`() {
        val error = ErrorCodeMapper.map(
            403,
            """{"code":"POLICY_DENIED","message":"Denied","correlation_id":"cid-1","details":{"code":"APPROVAL_FLAG_MISMATCH","expected":true}}""",
        )

        assertEquals(ErrorCode.APPROVAL_FLAG_MISMATCH, error.code)
        assertEquals("APPROVAL_FLAG_MISMATCH", error.rawCode)
        assertEquals("Denied", error.message)
        assertEquals("cid-1", error.correlationId)
        assertEquals(true, error.details["expected"])
    }

    @Test
    fun `delete preview required code is mapped from nested details`() {
        val error = ErrorCodeMapper.map(
            409,
            """{"code":"CONFLICT","message":"Preview first","details":{"code":"DELETE_PREVIEW_REQUIRED","paths":["a.txt"]}}""",
        )

        assertEquals(ErrorCode.DELETE_PREVIEW_REQUIRED, error.code)
        assertEquals(409, error.statusCode)
        assertEquals(listOf("a.txt"), error.details["paths"])
    }

    @Test
    fun `unknown codes keep their raw wire value`() {
        val error = ErrorCodeMapper.map(409, """{"code":"CONFLICT","details":{"code":"FUTURE_SERVER_CODE"}}""")

        assertEquals(ErrorCode.UNKNOWN, error.code)
        assertEquals("FUTURE_SERVER_CODE", error.rawCode)
    }

    @Test
    fun `malformed or empty bodies fall back to status based codes`() {
        assertEquals(ErrorCode.NOT_FOUND, ErrorCodeMapper.map(404, null).code)
        assertEquals(ErrorCode.RATE_LIMITED, ErrorCodeMapper.map(429, "not json").code)
        assertEquals(ErrorCode.INTERNAL_ERROR, ErrorCodeMapper.map(500, """{"unexpected":"shape"}""").code)
        assertNull(ErrorCodeMapper.map(500, null).correlationId)
    }
}

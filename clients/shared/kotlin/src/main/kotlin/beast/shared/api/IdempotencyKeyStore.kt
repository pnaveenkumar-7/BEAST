package beast.shared.api

import java.util.UUID
import java.util.concurrent.ConcurrentHashMap

fun interface IdempotencyKeyGenerator {
    fun generate(): String
}

object UuidIdempotencyKeyGenerator : IdempotencyKeyGenerator {
    override fun generate(): String = UUID.randomUUID().toString()
}

/**
 * Maps a logical operation key (screen + action + entity) to one generated wire key.
 * The generated key is sent as a header only; it is never part of a URL.
 */
interface IdempotencyKeyStore {
    fun keyFor(operationKey: String): String
}

class DefaultIdempotencyKeyStore(
    private val generator: IdempotencyKeyGenerator = UuidIdempotencyKeyGenerator,
) : IdempotencyKeyStore {
    private val keys = ConcurrentHashMap<String, String>()

    override fun keyFor(operationKey: String): String {
        require(operationKey.isNotBlank()) { "Operation key must not be blank" }
        return keys.computeIfAbsent(operationKey) { generator.generate() }
    }
}

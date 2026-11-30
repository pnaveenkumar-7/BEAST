package beast.shared.testsupport

import beast.shared.api.Clock
import beast.shared.api.IdempotencyKeyGenerator
import beast.shared.api.RandomSource
import beast.shared.api.RequestEvent
import beast.shared.api.RequestObserver
import beast.shared.api.RequestSpec
import beast.shared.api.ResponseSpec
import beast.shared.api.Sleeper
import beast.shared.api.Transport
import beast.shared.auth.TokenStore
import beast.shared.errors.NetworkException
import java.io.IOException
import java.util.concurrent.ConcurrentHashMap

/**
 * Deliberately insecure test double. Production Android Keystore and Windows Credential
 * Manager implementations arrive in P6/P7; this class must never be shipped in an app.
 */
class InMemoryTokenStore : TokenStore {
    private val tokens = ConcurrentHashMap<String, String>()

    override fun load(namespace: String): String? = tokens[namespace]

    override fun save(token: String, namespace: String) {
        tokens[namespace] = token
    }

    override fun clear(namespace: String) {
        tokens.remove(namespace)
    }
}

class RecordingTransport(
    private val responses: List<ResponseSpec> = emptyList(),
) : Transport {
    val requests = mutableListOf<RequestSpec>()
    var handler: ((RequestSpec, Int) -> ResponseSpec)? = null
    var throwOnCall: ((Int) -> Boolean)? = null

    override fun send(request: RequestSpec): ResponseSpec {
        val callNumber = requests.size + 1
        requests += request
        handler?.let { return it(request, callNumber) }
        if (throwOnCall?.invoke(callNumber) == true) {
            throw NetworkException("Simulated network failure", IOException("offline test double"))
        }
        val index = minOf(callNumber - 1, responses.lastIndex)
        return responses.getOrElse(index) { ResponseSpec(200, body = "{}") }
    }
}

class RecordingSleeper : Sleeper {
    val delays = mutableListOf<Long>()
    override fun sleep(millis: Long) {
        delays += millis
    }
}

class StubClock(var nowMillis: Long = 1_000L) : Clock {
    override fun nowMillis(): Long = nowMillis

    fun advance(millis: Long) {
        nowMillis += millis
    }
}

class StubRandom(private val value: Long = 0L) : RandomSource {
    override fun nextLong(): Long = value
}

class RecordingObserver : RequestObserver {
    val events = mutableListOf<RequestEvent>()
    override fun onEvent(event: RequestEvent) {
        events += event
    }
}

class SequenceKeyGenerator(private val keys: List<String>) : IdempotencyKeyGenerator {
    private var index = 0
    override fun generate(): String = keys[minOf(index++, keys.lastIndex)]
}

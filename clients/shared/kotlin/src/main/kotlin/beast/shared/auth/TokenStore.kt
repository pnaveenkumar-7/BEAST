package beast.shared.auth

/**
 * Platform-neutral token storage contract. Implementations live in later platform phases:
 * Android Keystore (P6) and Windows Credential Manager (P7). A token is never part of a URL,
 * an API response body contract, or a log event in this module.
 */
interface TokenStore {
    fun load(namespace: String = DEFAULT_NAMESPACE): String?
    fun save(token: String, namespace: String = DEFAULT_NAMESPACE)
    fun clear(namespace: String = DEFAULT_NAMESPACE)

    companion object {
        const val DEFAULT_NAMESPACE: String = "default"
    }
}

/**
 * Adds an immutable scope prefix to every namespace of a delegate store, so two clients
 * sharing the same secure storage cannot read or clear each other's tokens.
 */
class ScopedTokenStore(
    private val delegate: TokenStore,
    private val scope: String,
) : TokenStore {
    init {
        require(scope.isNotBlank()) { "Token scope must not be blank" }
        require(!scope.contains(NAMESPACE_SEPARATOR)) { "Token scope must not contain '$NAMESPACE_SEPARATOR'" }
    }

    private fun scoped(namespace: String): String {
        require(namespace.isNotBlank()) { "Token namespace must not be blank" }
        require(!namespace.contains(NAMESPACE_SEPARATOR)) { "Token namespace must not contain '$NAMESPACE_SEPARATOR'" }
        return scope + NAMESPACE_SEPARATOR + namespace
    }

    override fun load(namespace: String): String? = delegate.load(scoped(namespace))

    override fun save(token: String, namespace: String) = delegate.save(token, scoped(namespace))

    override fun clear(namespace: String) = delegate.clear(scoped(namespace))

    private companion object {
        const val NAMESPACE_SEPARATOR = ':'
    }
}

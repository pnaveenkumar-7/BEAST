package beast.shared.connectivity

import java.util.concurrent.CopyOnWriteArrayList

enum class ConnectivityState { ONLINE, OFFLINE, RECONNECTING }

enum class ConnectivityEvent {
    NETWORK_LOST,
    NETWORK_RESTORED,
    RECONNECT_STARTED,
    RECONNECT_SUCCEEDED,
    RECONNECT_FAILED,
}

/**
 * Small explicit offline state machine. Invalid events are ignored rather than throwing:
 * platform connectivity callbacks can race with retry callbacks.
 */
class ConnectivityStateMachine(initialState: ConnectivityState = ConnectivityState.ONLINE) {
    @Volatile
    private var currentState: ConnectivityState = initialState
    private val listeners = CopyOnWriteArrayList<(ConnectivityState, ConnectivityState) -> Unit>()

    val state: ConnectivityState
        get() = currentState

    fun addListener(listener: (oldState: ConnectivityState, newState: ConnectivityState) -> Unit) {
        listeners += listener
    }

    fun removeListener(listener: (ConnectivityState, ConnectivityState) -> Unit) {
        listeners -= listener
    }

    /** Returns true when the event caused a state change. */
    @Synchronized
    fun onEvent(event: ConnectivityEvent): Boolean {
        val next = when (currentState to event) {
            ConnectivityState.ONLINE to ConnectivityEvent.NETWORK_LOST -> ConnectivityState.OFFLINE
            ConnectivityState.OFFLINE to ConnectivityEvent.RECONNECT_STARTED -> ConnectivityState.RECONNECTING
            ConnectivityState.RECONNECTING to ConnectivityEvent.RECONNECT_SUCCEEDED -> ConnectivityState.ONLINE
            ConnectivityState.RECONNECTING to ConnectivityEvent.RECONNECT_FAILED -> ConnectivityState.OFFLINE
            ConnectivityState.RECONNECTING to ConnectivityEvent.NETWORK_LOST -> ConnectivityState.OFFLINE
            ConnectivityState.RECONNECTING to ConnectivityEvent.NETWORK_RESTORED -> ConnectivityState.ONLINE
            ConnectivityState.OFFLINE to ConnectivityEvent.NETWORK_RESTORED -> ConnectivityState.ONLINE
            else -> return false
        }
        val previous = currentState
        currentState = next
        listeners.forEach { it(previous, next) }
        return true
    }

    fun reportNetworkLost() = onEvent(ConnectivityEvent.NETWORK_LOST)

    fun reportNetworkRestored() = onEvent(ConnectivityEvent.NETWORK_RESTORED)

    fun beginReconnect() = onEvent(ConnectivityEvent.RECONNECT_STARTED)

    fun reconnectSucceeded() = onEvent(ConnectivityEvent.RECONNECT_SUCCEEDED)

    fun reconnectFailed() = onEvent(ConnectivityEvent.RECONNECT_FAILED)
}

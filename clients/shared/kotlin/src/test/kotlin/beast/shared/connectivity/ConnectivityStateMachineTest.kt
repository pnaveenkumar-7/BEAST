package beast.shared.connectivity

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

class ConnectivityStateMachineTest {
    @Test
    fun `reconnect cycle follows online offline reconnecting online`() {
        val machine = ConnectivityStateMachine()
        val transitions = mutableListOf<Pair<ConnectivityState, ConnectivityState>>()
        machine.addListener { oldState, newState -> transitions += oldState to newState }

        assertEquals(ConnectivityState.ONLINE, machine.state)
        assertTrue(machine.reportNetworkLost())
        assertEquals(ConnectivityState.OFFLINE, machine.state)
        assertTrue(machine.beginReconnect())
        assertEquals(ConnectivityState.RECONNECTING, machine.state)
        assertTrue(machine.reconnectSucceeded())
        assertEquals(ConnectivityState.ONLINE, machine.state)

        assertEquals(
            listOf(
                ConnectivityState.ONLINE to ConnectivityState.OFFLINE,
                ConnectivityState.OFFLINE to ConnectivityState.RECONNECTING,
                ConnectivityState.RECONNECTING to ConnectivityState.ONLINE,
            ),
            transitions,
        )
    }

    @Test
    fun `failed reconnect returns offline and restored network recovers`() {
        val machine = ConnectivityStateMachine()
        machine.reportNetworkLost()
        machine.beginReconnect()
        assertTrue(machine.reconnectFailed())
        assertEquals(ConnectivityState.OFFLINE, machine.state)
        assertTrue(machine.reportNetworkRestored())
        assertEquals(ConnectivityState.ONLINE, machine.state)
    }

    @Test
    fun `invalid events are ignored without notifying listeners`() {
        val machine = ConnectivityStateMachine()
        var notifications = 0
        machine.addListener { _, _ -> notifications++ }

        assertFalse(machine.beginReconnect())
        assertFalse(machine.reconnectSucceeded())
        assertEquals(ConnectivityState.ONLINE, machine.state)

        machine.reportNetworkLost()
        assertFalse(machine.reconnectSucceeded())
        assertEquals(ConnectivityState.OFFLINE, machine.state)

        machine.beginReconnect()
        assertFalse(machine.beginReconnect())
        assertEquals(ConnectivityState.RECONNECTING, machine.state)
        assertEquals(2, notifications)
    }
}

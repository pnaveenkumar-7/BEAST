/** Offline connectivity states shared by all client platforms. */
export type ConnectivityState = "ONLINE" | "OFFLINE" | "RECONNECTING";

export type ConnectivityEvent =
  | "GO_ONLINE"
  | "GO_OFFLINE"
  | "RECONNECT"
  | "RECONNECT_FAILED";

const TRANSITIONS: Readonly<
  Record<ConnectivityState, Readonly<Partial<Record<ConnectivityEvent, ConnectivityState>>>>
> = {
  ONLINE: {
    GO_ONLINE: "ONLINE",
    GO_OFFLINE: "OFFLINE",
    RECONNECT_FAILED: "OFFLINE",
  },
  OFFLINE: {
    GO_OFFLINE: "OFFLINE",
    GO_ONLINE: "ONLINE",
    RECONNECT: "RECONNECTING",
  },
  RECONNECTING: {
    GO_ONLINE: "ONLINE",
    GO_OFFLINE: "OFFLINE",
    RECONNECT_FAILED: "OFFLINE",
  },
};

export type ConnectivityListener = (
  state: ConnectivityState,
  previous: ConnectivityState,
) => void;

/** Small deterministic state machine; invalid transitions are no-ops. */
export class ConnectivityStateMachine {
  private state: ConnectivityState = "ONLINE";
  private readonly listeners = new Set<ConnectivityListener>();

  get current(): ConnectivityState {
    return this.state;
  }

  dispatch(event: ConnectivityEvent): ConnectivityState {
    const next = TRANSITIONS[this.state][event];
    if (next === undefined || next === this.state) return this.state;

    const previous = this.state;
    this.state = next;
    for (const listener of this.listeners) listener(next, previous);
    return next;
  }

  markOnline(): void {
    this.dispatch("GO_ONLINE");
  }

  markOffline(): void {
    this.dispatch("GO_OFFLINE");
  }

  startReconnecting(): void {
    this.dispatch("RECONNECT");
  }

  failReconnection(): void {
    this.dispatch("RECONNECT_FAILED");
  }

  subscribe(listener: ConnectivityListener): () => void {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  }
}

import { describe, expect, it } from "vitest";
import {
  ConnectivityStateMachine,
  type ConnectivityState,
} from "../src";

describe("ConnectivityStateMachine", () => {
  it("moves ONLINE -> OFFLINE -> RECONNECTING -> ONLINE and notifies listeners", () => {
    const machine = new ConnectivityStateMachine();
    const seen: Array<[ConnectivityState, ConnectivityState]> = [];
    const unsubscribe = machine.subscribe((state, previous) => {
      seen.push([previous, state]);
    });

    expect(machine.current).toBe("ONLINE");
    machine.markOffline();
    expect(machine.current).toBe("OFFLINE");
    machine.startReconnecting();
    expect(machine.current).toBe("RECONNECTING");
    machine.failReconnection();
    expect(machine.current).toBe("OFFLINE");
    machine.startReconnecting();
    machine.markOnline();
    expect(machine.current).toBe("ONLINE");

    expect(seen).toEqual([
      ["ONLINE", "OFFLINE"],
      ["OFFLINE", "RECONNECTING"],
      ["RECONNECTING", "OFFLINE"],
      ["OFFLINE", "RECONNECTING"],
      ["RECONNECTING", "ONLINE"],
    ]);

    unsubscribe();
    machine.markOffline();
    expect(seen).toHaveLength(5);
  });
});

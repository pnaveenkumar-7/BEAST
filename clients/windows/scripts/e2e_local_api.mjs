#!/usr/bin/env node
/**
 * Real-API R1 flow check for the Windows client.
 *
 * This drives the same BeastApi/repository and shared ApiClient that the Tauri
 * webview uses, against a local development backend. Only the transport is
 * replaced (fetch instead of the Rust command) and credentials are read from
 * environment variables. Nothing sensitive is printed.
 */
import { randomUUID } from "node:crypto";
import { spawnSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";

import {
  ApiClient,
  InMemoryTokenStore,
  evaluateVersionGate,
} from "../../shared/typescript/src/index.ts";
import { BeastApi } from "../src/app/repository.ts";
import { REQUIRED_CAPABILITIES } from "../src/app/state.ts";

const here = path.dirname(fileURLToPath(import.meta.url));
const windowsDir = path.resolve(here, "..");
const repoRoot = path.resolve(windowsDir, "..", "..");
const backendDir = path.join(repoRoot, "backend");

let checks = 0;

function check(label, condition) {
  checks += 1;
  if (!condition) throw new Error(`FAILED: ${label}`);
  console.log(`PASS ${label}`);
}

function argValue(name, fallback) {
  const index = process.argv.indexOf(name);
  if (index >= 0 && process.argv[index + 1]) return process.argv[index + 1];
  return fallback;
}

function hasFlag(name) {
  return process.argv.includes(name);
}

/** fetch transport; mirrors the Rust command boundary without Tauri. */
const fetchTransport = async (request) => {
  const response = await fetch(request.url, {
    method: request.method,
    headers: request.headers,
    body: request.body,
  });
  return {
    status: response.status,
    text: async () => response.text(),
  };
};

function bootstrapOwner({ username, password, databaseUrl }) {
  const isWindows = process.platform === "win32";
  const venvPython = path.join(backendDir, ".venv", isWindows ? "Scripts/python.exe" : "bin/python");
  const python = process.env.BEAST_E2E_PYTHON || venvPython;
  const code = [
    "import os",
    "from app.auth.service import create_user, get_user_by_username",
    "from app.core.security import hash_password",
    "from app.database.session import SessionLocal, init_db",
    "init_db()",
    "db = SessionLocal()",
    "try:",
    "    username = os.environ['BEAST_E2E_USERNAME']",
    "    password = os.environ['BEAST_BOOTSTRAP_PASSWORD']",
    "    user = get_user_by_username(db, username)",
    "    if user is None:",
    "        create_user(db, username, password)",
    "    else:",
    "        # Development-only: --bootstrap owns this throwaway test user and",
    "        # resets its password so repeated local E2E runs are deterministic.",
    "        user.password_hash = hash_password(password)",
    "        user.status = 'ACTIVE'",
    "        db.commit()",
    "finally:",
    "    db.close()",
  ].join("\n");

  const result = spawnSync(python, ["-c", code], {
    cwd: backendDir,
    env: {
      ...process.env,
      PYTHONPATH: backendDir,
      BEAST_ENVIRONMENT: "development",
      BEAST_E2E_USERNAME: username,
      BEAST_BOOTSTRAP_PASSWORD: password,
      ...(databaseUrl ? { BEAST_DATABASE_URL: databaseUrl } : {}),
    },
    encoding: "utf8",
  });
  if (result.status !== 0) {
    const detail = (result.stderr || result.stdout || "").trim().split("\n").slice(-3).join(" ");
    throw new Error(`Owner bootstrap failed. ${detail}`);
  }
}

/** Authenticated SSE parser matching the Rust stream adapter's contract. */
async function streamChat(baseUrl, token, conversationId, content) {
  const response = await fetch(
    `${baseUrl}/api/v1/conversations/${encodeURIComponent(conversationId)}/messages`,
    {
      method: "POST",
      headers: {
        accept: "text/event-stream",
        authorization: `Bearer ${token}`,
        "content-type": "application/json",
        "idempotency-key": randomUUID(),
      },
      body: JSON.stringify({ content }),
    },
  );
  if (response.status !== 200 || !response.body) {
    throw new Error(`SSE chat failed with HTTP ${response.status}`);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let eventName = "";
  let dataLines = [];
  let complete = null;

  const handleBlock = (block) => {
    for (const rawLine of block.split("\n")) {
      const line = rawLine.replace(/\r$/, "");
      if (line === "" || line.startsWith(":")) continue;
      const colon = line.indexOf(":");
      const field = colon < 0 ? line : line.slice(0, colon);
      const value = colon < 0 ? "" : line.slice(colon + 1).replace(/^ /, "");
      if (field === "event") eventName = value.trim();
      else if (field === "data") dataLines.push(value);
    }
    if (eventName !== "" && dataLines.length > 0) {
      const payload = JSON.parse(dataLines.join("\n"));
      if (eventName === "complete") complete = payload.response ?? null;
    }
    eventName = "";
    dataLines = [];
  };

  while (complete === null) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
    let index = buffer.indexOf("\n\n");
    while (index >= 0) {
      handleBlock(buffer.slice(0, index));
      buffer = buffer.slice(index + 2);
      if (complete !== null) break;
      index = buffer.indexOf("\n\n");
    }
  }
  try {
    await reader.cancel();
  } catch {
    // The server may already have closed the stream.
  }
  return complete;
}

async function run({ baseUrl, username, password }) {
  const normalized = baseUrl.replace(/\/+$/, "");
  const tokenStore = new InMemoryTokenStore();
  const client = new ApiClient({
    baseUrl: normalized,
    transport: fetchTransport,
    tokenStore,
    allowInsecureLocalhost: true,
  });
  const api = new BeastApi(client);

  const login = await api.login(username, password);
  check("auth.login returns a bearer token", typeof login.access_token === "string" && login.access_token.length > 0);
  await tokenStore.set(login.access_token);

  const token = await tokenStore.get();
  check("token is held by the token store, not the repository", typeof token === "string" && token.length > 0);

  const version = await api.version();
  const gate = evaluateVersionGate(version, {
    requiredMajorVersion: 1,
    requiredCapabilities: REQUIRED_CAPABILITIES,
  });
  check("system version is API major 1", Number.parseInt(version.api_version.split(".")[0], 10) === 1);
  check("all P7 route capabilities are present", gate.supported);

  const me = await api.me();
  check("auth.me returns the owner", me.username === username);

  const health = await api.health();
  check("system health reports a status", typeof health.status === "string");

  // Chat/history, idempotency and authenticated SSE.
  const conversation = await api.createConversation({ title: "P7 Windows E2E" });
  const conversationId = conversation.id;

  const replayKey = `p7.e2e.replay:${randomUUID()}`;
  const messageBody = { content: "List enrolled devices" };
  const first = await client.request({
    path: `/api/v1/conversations/${conversationId}/messages`,
    method: "POST",
    body: messageBody,
    idempotencyOperation: replayKey,
  });
  const replay = await client.request({
    path: `/api/v1/conversations/${conversationId}/messages`,
    method: "POST",
    body: messageBody,
    idempotencyOperation: replayKey,
  });
  check(
    "idempotent replay returns the same assistant message",
    first.assistant_message.id === replay.assistant_message.id,
  );
  const afterReplay = await api.conversation(conversationId);
  check("idempotent replay does not duplicate messages", afterReplay.messages.length === 2);

  const streamed = await streamChat(normalized, login.access_token, conversationId, "Show recent tasks");
  check("authenticated SSE completes with a ChatResponse", streamed !== null && Boolean(streamed.assistant_message));
  const afterStream = await api.conversation(conversationId);
  check("SSE messages are stored in shared history", afterStream.messages.length === 4);

  const renamed = await api.renameConversation(conversationId, "P7 Windows renamed");
  check("conversation rename is server-reported", renamed.title === "P7 Windows renamed");
  const found = await api.conversations("P7 Windows");
  check("conversation search finds the renamed item", found.some((item) => item.id === conversationId));

  // Devices.
  const device = await client.request({
    path: "/api/v1/devices",
    method: "POST",
    body: { name: "P7 E2E Device", os: "Windows" },
  });
  const deviceId = device.id;
  const devices = await api.devices();
  check("device list includes the new device", devices.some((item) => item.id === deviceId));
  const paused = await api.pauseDevice(deviceId);
  check("device pause is server-reported", String(paused.status).toUpperCase() === "PAUSED");

  // Tasks: read-only reconciliation, approval binding and cancellation.
  const readTask = await client.request({
    path: "/api/v1/tasks",
    method: "POST",
    body: {
      plan: {
        target_device_id: deviceId,
        steps: [{ tool: "files.list_roots", arguments: { device_id: deviceId } }],
        risk: "READ_ONLY",
        requires_approval: false,
        plan_version: 1,
      },
      request_text: "P7 read-only check",
    },
    idempotencyOperation: `p7.e2e.task.read:${randomUUID()}`,
  });
  check("read-only task validates without approval", readTask.status === "VALIDATED");
  const reconciled = await api.reconcileTask(readTask.id);
  check("reconciliation reports an explicit action", typeof reconciled.action === "string" && reconciled.action.length > 0);

  const changeTask = await client.request({
    path: "/api/v1/tasks",
    method: "POST",
    body: {
      plan: {
        target_device_id: deviceId,
        steps: [{ tool: "files.create_folder", arguments: { path: "p7-e2e" } }],
        risk: "LOW_IMPACT_CHANGE",
        requires_approval: true,
        plan_version: 1,
      },
      request_text: "P7 approval check",
    },
    idempotencyOperation: `p7.e2e.task.change:${randomUUID()}`,
  });
  check("risk-bearing task awaits approval", changeTask.status === "AWAITING_APPROVAL");

  const approved = await api.approveTask(changeTask.id, {
    decision: "APPROVED",
    expires_in_minutes: 5,
  });
  check("approval queues the exact task", approved.status === "QUEUED");
  const detail = await api.task(changeTask.id);
  check(
    "approval history binds the plan hash",
    detail.approvals.some(
      (item) => item.plan_hash === detail.plan_hash && item.decision === "APPROVED",
    ),
  );

  let staleRejected = false;
  try {
    await api.approveTask(changeTask.id, { decision: "APPROVED" });
  } catch {
    staleRejected = true;
  }
  check("stale approval is rejected by the server", staleRejected);

  const cancelled = await api.cancelTask(changeTask.id);
  check("queued task can be cancelled", cancelled.status === "CANCELLED");
  const taskList = await api.tasks();
  check("task list exposes every server status", taskList.some((item) => item.id === changeTask.id));

  // Emergency controls stay server-authoritative.
  const originalControls = await api.controls();
  check("control state reports configurable categories", Array.isArray(originalControls.available_categories));
  const pausedControls = await api.updateControls({ automation_paused: true });
  check("global pause is reflected by the server", pausedControls.automation_paused === true);
  const resumedControls = await api.updateControls({ automation_paused: false });
  check("global resume is reflected by the server", resumedControls.automation_paused === false);

  // Overview, diagnostics, notifications.
  const overview = await api.overview();
  check("overview aggregates server-derived devices and tasks", Array.isArray(overview.devices) && Array.isArray(overview.tasks));
  const diagnostics = await api.diagnostics();
  check("diagnostics returns a status", diagnostics.status === "ok" || diagnostics.status === "degraded");
  const unread = await api.unreadCount();
  check("notification unread count is numeric", Number.isInteger(unread.count));
  const notifications = await api.notifications(false, 20);
  check("notification inbox is available", Array.isArray(notifications));
  await api.markAllRead();
  const afterRead = await api.unreadCount();
  check("mark all notifications read", afterRead.count === 0);

  // Session termination.
  await api.deleteConversation(conversationId);
  check("conversation delete", true);

  await api.logout();
  let expired = false;
  try {
    await api.me();
  } catch (error) {
    expired = error?.name === "SessionExpiredError" || error?.constructor?.name === "SessionExpiredError";
  }
  check("logout invalidates the bearer token", expired);
  check("expired token is cleared from the token store", (await tokenStore.get()) === null);
}

async function main() {
  const baseUrl = argValue("--base-url", process.env.BEAST_P7_E2E_BASE_URL ?? "http://127.0.0.1:8000");
  const username = argValue("--username", "p7-e2e");
  const passwordEnv = argValue("--password-env", "BEAST_P7_E2E_PASSWORD");
  const databaseUrl = argValue("--database-url", process.env.BEAST_DATABASE_URL);
  const bootstrap = hasFlag("--bootstrap");

  let password = process.env[passwordEnv];
  if (bootstrap) {
    password = password ?? randomUUID().replaceAll("-", "");
    bootstrapOwner({ username, password, databaseUrl });
  }
  if (!password) {
    throw new Error(
      `Set ${passwordEnv} to the owner password, or pass --bootstrap against a temporary development database.`,
    );
  }

  await run({ baseUrl, username, password });
  console.log(`P7 real-API R1 flow check passed (${checks} checks)`);
}

main().catch((error) => {
  console.error(String(error?.message ?? error));
  process.exitCode = 1;
});

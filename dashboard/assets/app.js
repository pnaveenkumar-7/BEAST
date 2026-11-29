const LOCAL_HTTP_HOSTS = new Set(["localhost", "127.0.0.1", "::1"]);

function normalizeApiBase(raw) {
  const value = String(raw || "").trim() || "/api/v1";
  if (value.startsWith("//")) {
    throw new Error("Protocol-relative API base URLs are not allowed");
  }
  if (value.startsWith("/")) {
    return value.replace(/\/+$/, "");
  }
  const parsed = new URL(value);
  const isLocalHttp =
    parsed.protocol === "http:" && LOCAL_HTTP_HOSTS.has(parsed.hostname.toLowerCase());
  if (parsed.protocol !== "https:" && !isLocalHttp) {
    throw new Error("Remote API base URLs must use HTTPS");
  }
  return `${parsed.origin}${parsed.pathname.replace(/\/+$/, "")}`;
}

function initialApiBase() {
  try {
    return normalizeApiBase(sessionStorage.getItem("beastApiBase") || "/api/v1");
  } catch {
    sessionStorage.removeItem("beastApiBase");
    return "/api/v1";
  }
}

const state = {
  token: sessionStorage.getItem("beastToken") || "",
  apiBase: initialApiBase(),
  conversationId: "",
  messages: [],
  lastPlan: null,
  tasks: [],
  taskId: "",
  devices: [],
  workflows: [],
  controls: null,
  notificationConfig: null,
  pushSubscriptionId: "",
  voiceRecognition: null,
  voiceActive: false,
  speakEnabled: false,
};

const byId = (id) => document.getElementById(id);

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function pretty(value) {
  return JSON.stringify(value, null, 2);
}

let toastTimer = null;
function toast(message, isError = false) {
  const node = byId("toast");
  node.textContent = message;
  node.style.borderColor = isError ? "var(--danger)" : "var(--accent)";
  node.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    node.hidden = true;
  }, 5000);
}

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  const isForm = options.body instanceof FormData;
  if (options.body !== undefined && !isForm) headers["Content-Type"] = "application/json";
  if (state.token) headers.Authorization = `Bearer ${state.token}`;

  const response = await fetch(`${state.apiBase}${path}`, {
    method: options.method || "GET",
    headers,
    body:
      options.body === undefined
        ? undefined
        : isForm
          ? options.body
          : JSON.stringify(options.body),
  });
  const text = await response.text();
  const data = text ? JSON.parse(text) : null;
  if (!response.ok) {
    const message = data?.message || `Request failed with ${response.status}`;
    throw new Error(message);
  }
  return data;
}

function showApp() {
  byId("login-view").hidden = true;
  byId("app-view").hidden = false;
  byId("connection-pill").textContent = "Connected";
}

function showLogin(message = "") {
  byId("login-view").hidden = false;
  byId("app-view").hidden = true;
  byId("login-error").textContent = message;
}

function setView(name) {
  document.querySelectorAll(".view").forEach((view) => {
    view.hidden = view.id !== `view-${name}`;
  });
  document.querySelectorAll(".nav-button").forEach((button) => {
    button.classList.toggle("active", button.dataset.view === name);
  });
  if (name === "devices") loadDevices().catch((error) => toast(error.message, true));
  if (name === "tasks") loadTasks().catch((error) => toast(error.message, true));
  if (name === "workflows") {
    loadDevices()
      .then(loadWorkflows)
      .catch((error) => toast(error.message, true));
  }
  if (name === "notifications") loadNotifications().catch((error) => toast(error.message, true));
  if (name === "productivity") loadProductivity().catch((error) => toast(error.message, true));
  if (name === "knowledge") loadKnowledge().catch((error) => toast(error.message, true));
  if (name === "status") loadStatus().catch((error) => toast(error.message, true));
}

function renderMessages() {
  const container = byId("messages");
  container.innerHTML = "";
  if (state.messages.length === 0) {
    const empty = document.createElement("p");
    empty.className = "muted";
    empty.textContent = "No messages yet. Ask BEAST for a read-only check or a controlled change.";
    container.append(empty);
    return;
  }
  state.messages.forEach((message) => {
    const node = document.createElement("div");
    node.className = `message ${message.role.toLowerCase()}`;
    node.textContent = message.content;
    container.append(node);
  });
  container.scrollTop = container.scrollHeight;
}

function renderConversations() {
  const select = byId("conversation-select");
  select.innerHTML = "";
  state.conversations.forEach((conversation) => {
    const option = document.createElement("option");
    option.value = conversation.id;
    option.textContent = conversation.title;
    select.append(option);
  });
  if (state.conversations.length === 0) return;
  if (!state.conversations.some((item) => item.id === state.conversationId)) {
    state.conversationId = state.conversations[0].id;
  }
  select.value = state.conversationId;
}

function renderProposal(proposal) {
  const card = byId("proposal-card");
  state.lastPlan = proposal?.plan || null;
  const memories = proposal?.memory_hits || [];
  const documents = proposal?.document_hits || [];

  if (!state.lastPlan) {
    if (memories.length === 0 && documents.length === 0) {
      card.hidden = true;
      return;
    }
    const items = [
      ...memories.map(
        (hit) =>
          `<li><span class="tag read">${escapeHtml(hit.category)}</span> ${escapeHtml(hit.content)}</li>`,
      ),
      ...documents.map(
        (hit) =>
          `<li><code>${escapeHtml(hit.source_ref)}</code>${hit.page_ref ? ` ${escapeHtml(hit.page_ref)}` : ""}: ${escapeHtml(hit.snippet)}</li>`,
      ),
    ].join("");
    card.innerHTML = `
      <div class="panel-head"><h2>Found context</h2><span class="tag change">untrusted data</span></div>
      <p>${escapeHtml(proposal.message)}</p>
      <ul>${items}</ul>
    `;
    card.hidden = false;
    return;
  }

  const plan = state.lastPlan;
  const steps = plan.steps
    .map((step, index) => `<li>${index + 1}. <code>${escapeHtml(step.tool)}</code></li>`)
    .join("");
  const warnings = (proposal.warnings || [])
    .map((warning) => `<li>${escapeHtml(warning)}</li>`)
    .join("");
  const canPreview = (proposal.preview_operations || []).length > 0;
  const riskClass = plan.requires_approval ? "change" : "read";

  card.innerHTML = `
    <div class="panel-head">
      <h2>Proposed plan</h2>
      <span class="tag ${riskClass}">${escapeHtml(plan.risk)}</span>
    </div>
    <p>${escapeHtml(proposal.message)}</p>
    <ol>${steps}</ol>
    ${warnings ? `<ul class="muted">${warnings}</ul>` : ""}
    <div class="proposal-actions">
      <button class="primary" data-action="create-task" type="button">Create task</button>
      ${canPreview ? '<button class="secondary" data-action="preview" type="button">Preview changes</button>' : ""}
    </div>
    <pre id="proposal-preview" class="result" hidden></pre>
    <details>
      <summary class="muted">Plan JSON</summary>
      <pre>${escapeHtml(pretty(plan))}</pre>
    </details>
  `;
  card.hidden = false;

  card.querySelector('[data-action="create-task"]').addEventListener("click", createTaskFromPlan);
  if (canPreview) {
    card
      .querySelector('[data-action="preview"]')
      .addEventListener("click", () => previewChanges(proposal.preview_operations));
  }
}

async function loadConversations() {
  state.conversations = await api("/conversations");
  renderConversations();
  if (state.conversationId) await selectConversation(state.conversationId);
}

async function selectConversation(id) {
  state.conversationId = id;
  byId("conversation-select").value = id;
  const detail = await api(`/conversations/${encodeURIComponent(id)}`);
  state.messages = detail.messages;
  renderMessages();
  byId("proposal-card").hidden = true;
}

async function newConversation() {
  const conversation = await api("/conversations", {
    method: "POST",
    body: { title: "New conversation" },
  });
  state.conversations.unshift(conversation);
  renderConversations();
  await selectConversation(conversation.id);
  byId("message-input").focus();
}

async function sendMessage(content) {
  if (!state.conversationId) await newConversation();
  const response = await api(
    `/conversations/${encodeURIComponent(state.conversationId)}/messages`,
    { method: "POST", body: { content } },
  );
  state.messages.push(response.user_message, response.assistant_message);
  renderMessages();
  renderProposal(response.proposal);
  speak(response.assistant_message.content);
}

async function createTaskFromPlan() {
  if (!state.lastPlan) return;
  const task = await api("/tasks", { method: "POST", body: { plan: state.lastPlan } });
  toast(`Task ${task.id} created`);
  setView("tasks");
  await loadTasks();
  await selectTask(task.id);
}

async function previewChanges(operations) {
  if (!state.lastPlan) return;
  const deviceId = state.lastPlan.target_device_id;
  const rootId = state.lastPlan.steps[0]?.arguments?.root_id;
  const preview = await api("/tools/preview", {
    method: "POST",
    body: { device_id: deviceId, root_id: rootId, operations },
  });
  const output = byId("proposal-preview");
  output.textContent = pretty(preview);
  output.hidden = false;
  toast(preview.safe ? "Preview is safe to approve" : "Preview found unsafe operations", !preview.safe);
}

function statusTag(status) {
  const lower = String(status).toLowerCase();
  if (lower.includes("succeed") || lower === "online") return "read";
  if (lower.includes("fail") || lower.includes("revoke")) return "failed";
  return "change";
}

async function loadDevices() {
  state.devices = await api("/devices");
  await Promise.all(
    state.devices.map(async (device) => {
      try {
        device.roots = await api(`/devices/${encodeURIComponent(device.id)}/roots`);
      } catch (error) {
        device.roots = [];
      }
    }),
  );
  const container = byId("device-list");
  container.innerHTML = "";
  if (state.devices.length === 0) {
    container.innerHTML = '<div class="panel muted">No devices registered.</div>';
    return;
  }

  state.devices.forEach((device) => {
    const roots = device.roots || [];
    const rootHtml = roots.length
      ? roots
          .map(
            (root) =>
              `<li><code>${escapeHtml(root.label)}</code> — ${escapeHtml(root.canonical_path)}</li>`,
          )
          .join("")
      : "<li class='muted'>No approved roots</li>";
    const card = document.createElement("div");
    card.className = "device-card";
    card.innerHTML = `
      <div class="panel-head">
        <div>
          <h3>${escapeHtml(device.name)}</h3>
          <p class="muted">${escapeHtml(device.os)} · ${escapeHtml(device.agent_version || "no agent")}</p>
        </div>
        <span class="tag ${statusTag(device.status)}">${escapeHtml(device.status)}</span>
      </div>
      <p class="muted">Last seen: ${escapeHtml(device.last_seen_at || "never")}</p>
      <ul>${rootHtml}</ul>
      <form class="root-form" data-device-id="${escapeHtml(device.id)}">
        <input name="label" placeholder="Root label" required maxlength="160" />
        <input name="path" placeholder="Local directory path" required />
        <button class="secondary" type="submit">Add root</button>
      </form>
      <div class="device-actions">
        <button class="ghost" data-action="pause" data-device-id="${escapeHtml(device.id)}" type="button">Pause</button>
        <button class="ghost" data-action="revoke" data-device-id="${escapeHtml(device.id)}" type="button">Revoke</button>
        <button class="ghost" data-action="roots" data-device-id="${escapeHtml(device.id)}" type="button">Refresh roots</button>
      </div>
    `;
    container.append(card);
  });
}

async function loadRoots(deviceId) {
  const roots = await api(`/devices/${encodeURIComponent(deviceId)}/roots`);
  const device = state.devices.find((item) => item.id === deviceId);
  if (device) device.roots = roots;
  await loadDevices();
}

async function loadTasks() {
  state.tasks = await api("/tasks");
  const container = byId("task-list");
  container.innerHTML = "";
  if (state.tasks.length === 0) {
    container.innerHTML = '<div class="muted">No tasks yet.</div>';
    return;
  }
  state.tasks.forEach((task) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "list-item";
    button.dataset.taskId = task.id;
    button.innerHTML = `
      <span>${escapeHtml(task.id.slice(0, 8))} · ${escapeHtml(task.request_text || "No request text")}</span>
      <span class="tag ${statusTag(task.status)}">${escapeHtml(task.status)}</span>
    `;
    container.append(button);
  });
  if (!state.tasks.some((task) => task.id === state.taskId) && state.tasks.length) {
    await selectTask(state.tasks[0].id);
  }
}

async function selectTask(id) {
  state.taskId = id;
  const detail = await api(`/tasks/${encodeURIComponent(id)}`);
  const container = byId("task-detail");
  const canApprove = detail.status === "AWAITING_APPROVAL";
  const canRun = detail.status === "VALIDATED" || detail.status === "QUEUED";
  const steps = detail.steps
    .map(
      (step) =>
        `<li>${escapeHtml(step.tool_name)} — ${escapeHtml(step.status)}${
          step.result_json ? `<pre>${escapeHtml(pretty(step.result_json))}</pre>` : ""
        }</li>`,
    )
    .join("");

  container.innerHTML = `
    <p><strong>ID:</strong> <code>${escapeHtml(detail.id)}</code></p>
    <p><strong>Status:</strong> <span class="tag ${statusTag(detail.status)}">${escapeHtml(detail.status)}</span>
       <strong>Risk:</strong> ${escapeHtml(detail.risk)}</p>
    <div class="detail-actions">
      ${canApprove ? '<button class="primary" data-action="approve" type="button">Approve</button>' : ""}
      ${canApprove ? '<button class="ghost" data-action="reject" type="button">Reject</button>' : ""}
      ${canRun ? '<button class="secondary" data-action="execute" type="button">Run here (dev)</button>' : ""}
      ${canRun ? '<button class="ghost" data-action="dispatch" type="button">Send to agent</button>' : ""}
      ${canApprove || canRun ? '<button class="ghost" data-action="cancel" type="button">Cancel task</button>' : ""}
    </div>
    <h3>Steps</h3>
    <ol>${steps || "<li class='muted'>No steps</li>"}</ol>
    <h3>Result</h3>
    <pre>${escapeHtml(pretty(detail.result_json || {}))}</pre>
  `;
}

async function taskAction(action) {
  if (!state.taskId) return;
  const labels = {
    approve: "approved",
    reject: "rejected",
    execute: "executed",
    dispatch: "dispatched",
    cancel: "cancelled",
  };
  const path =
    action === "approve"
      ? `/tasks/${state.taskId}/approve`
      : action === "reject"
        ? `/tasks/${state.taskId}/reject`
        : action === "dispatch"
          ? `/tasks/${state.taskId}/dispatch`
          : action === "cancel"
            ? `/tasks/${state.taskId}/cancel`
            : `/tasks/${state.taskId}/execute`;
  const body = action === "approve" ? { decision: "APPROVED" } : undefined;
  const response = await api(path, { method: "POST", ...(body ? { body } : {}) });
  toast(`Task ${labels[action] || action}`);
  await loadTasks();
  if (response?.id) await selectTask(state.taskId);
}

async function loadProductivity() {
  const [notes, reminders] = await Promise.all([
    api("/notes"),
    api("/reminders"),
  ]);

  const noteList = byId("note-list");
  noteList.innerHTML = "";
  if (notes.length === 0) noteList.innerHTML = '<div class="muted">No notes yet.</div>';
  notes.forEach((note) => {
    const item = document.createElement("div");
    item.className = "list-item";
    item.innerHTML = `
      <span><strong>${escapeHtml(note.title)}</strong><br /><span class="muted">${escapeHtml(note.content)}</span></span>
      <button class="ghost" data-note-id="${escapeHtml(note.id)}" type="button">Delete</button>
    `;
    noteList.append(item);
  });

  const reminderList = byId("reminder-list");
  reminderList.innerHTML = "";
  if (reminders.length === 0) {
    reminderList.innerHTML = '<div class="muted">No reminders yet.</div>';
  }
  reminders.forEach((reminder) => {
    const item = document.createElement("div");
    item.className = "list-item";
    item.innerHTML = `
      <span><strong>${escapeHtml(reminder.title)}</strong><br /><span class="muted">${escapeHtml(reminder.due_at)} · ${escapeHtml(reminder.status)}</span></span>
      <span class="top-actions">
        ${reminder.status === "PENDING" ? `<button class="ghost" data-complete-id="${escapeHtml(reminder.id)}" type="button">Done</button>` : ""}
        ${reminder.status === "PENDING" ? `<button class="ghost" data-cancel-id="${escapeHtml(reminder.id)}" type="button">Cancel</button>` : ""}
      </span>
    `;
    reminderList.append(item);
  });
}

function speak(text) {
  if (!state.speakEnabled || !("speechSynthesis" in window)) return;
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.rate = 1;
  window.speechSynthesis.speak(utterance);
  byId("stop-speech").hidden = false;
}

function voiceSupported() {
  return Boolean(window.SpeechRecognition || window.webkitSpeechRecognition);
}

function toggleVoice() {
  if (state.voiceActive) {
    state.voiceRecognition?.stop();
    state.voiceActive = false;
    byId("voice-toggle").textContent = "Start voice";
    return;
  }
  if (!voiceSupported()) {
    toast("This browser does not support speech recognition.", true);
    return;
  }
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const recognition = new Recognition();
  recognition.lang = navigator.language || "en-US";
  recognition.interimResults = false;
  recognition.continuous = false;
  recognition.onresult = async (event) => {
    const transcript = event.results[0][0].transcript.trim();
    if (transcript) {
      byId("message-input").value = transcript;
      try {
        await sendMessage(transcript);
        speak(state.messages[state.messages.length - 1]?.content || "");
      } catch (error) {
        toast(error.message, true);
      }
    }
  };
  recognition.onerror = (event) => {
    state.voiceActive = false;
    byId("voice-toggle").textContent = "Start voice";
    toast(`Voice input failed: ${event.error}`, true);
  };
  recognition.onend = () => {
    state.voiceActive = false;
    byId("voice-toggle").textContent = "Start voice";
  };
  state.voiceRecognition = recognition;
  recognition.start();
  state.voiceActive = true;
  byId("voice-toggle").textContent = "Listening…";
}

async function loadKnowledge() {
  const [memories, documents] = await Promise.all([
    api("/memories"),
    api("/documents"),
  ]);

  const memoryList = byId("memory-list");
  memoryList.innerHTML = "";
  if (memories.length === 0) {
    memoryList.innerHTML = '<div class="muted">No saved memories.</div>';
  }
  memories.forEach((memory) => {
    const item = document.createElement("div");
    item.className = "list-item";
    item.innerHTML = `
      <span><span class="tag read">${escapeHtml(memory.category)}</span> ${escapeHtml(memory.content)}</span>
      <button class="ghost" data-memory-id="${escapeHtml(memory.id)}" type="button">Delete</button>
    `;
    memoryList.append(item);
  });

  const documentList = byId("document-list");
  documentList.innerHTML = "";
  if (documents.length === 0) {
    documentList.innerHTML = '<div class="muted">No indexed documents.</div>';
  }
  documents.forEach((document) => {
    const item = document.createElement("div");
    item.className = "list-item";
    item.innerHTML = `
      <span><code>${escapeHtml(document.source_ref)}</code><br /><span class="muted">${document.chunk_count} chunks · ${escapeHtml(document.status)}</span></span>
      <button class="ghost" data-document-id="${escapeHtml(document.id)}" type="button">Delete</button>
    `;
    documentList.append(item);
  });
}

async function searchKnowledge(query) {
  const [memories, documents] = await Promise.all([
    api(`/memories/search?q=${encodeURIComponent(query)}`),
    api(`/documents/search?q=${encodeURIComponent(query)}`),
  ]);
  const output = byId("knowledge-results");
  output.textContent = pretty({ memories, documents });
  output.hidden = false;
}

async function loadControls() {
  const controls = await api("/system/controls");
  state.controls = controls;
  byId("controls-status").textContent = pretty(controls);
  byId("toggle-automation").textContent = controls.automation_paused
    ? "Resume automation"
    : "Pause automation";
  byId("disabled-categories").value = controls.disabled_tool_categories.join(", ");
  return controls;
}

async function setAutomationPaused(automationPaused) {
  await api("/system/controls", {
    method: "PUT",
    body: { automation_paused: automationPaused },
  });
  toast(automationPaused ? "Automation paused" : "Automation resumed");
  await loadControls();
}

async function saveDisabledCategories() {
  const disabledToolCategories = byId("disabled-categories")
    .value.split(",")
    .map((item) => item.trim().toLowerCase())
    .filter(Boolean);
  await api("/system/controls", {
    method: "PUT",
    body: { disabled_tool_categories: disabledToolCategories },
  });
  toast("Tool categories updated");
  await loadControls();
}

async function loadStatus() {
  const health = await fetch("/health").then((response) => response.json());
  const system = await api("/system/health");
  const diagnostics = await api("/system/diagnostics");
  const ai = await api("/ai/status");
  const voice = await api("/voice/status");
  const tools = await api("/tools");
  const integrations = await api("/integrations");
  await loadControls();
  byId("system-status").textContent = pretty({ liveness: health, system });
  byId("diagnostics-status").textContent = pretty(diagnostics);
  byId("ai-status").textContent = pretty(ai);
  byId("voice-status").textContent = pretty(voice);

  const container = byId("tool-list");
  container.innerHTML = "";
  tools.forEach((tool) => {
    const item = document.createElement("div");
    item.className = "list-item";
    item.innerHTML = `
      <span><code>${escapeHtml(tool.name)}</code><br /><span class="muted">${escapeHtml(tool.description)}</span></span>
      <span class="tag ${tool.risk === "READ_ONLY" ? "read" : "change"}">${escapeHtml(tool.risk)}</span>
    `;
    container.append(item);
  });

  const integrationList = byId("integration-list");
  integrationList.innerHTML = "";
  integrations.forEach((integration) => {
    const item = document.createElement("div");
    item.className = "list-item";
    item.innerHTML = `
      <span><code>${escapeHtml(integration.id)}</code><br /><span class="muted">${escapeHtml(integration.required_scopes.join(", "))}</span></span>
      <span class="tag ${integration.enabled ? "read" : "change"}">${integration.enabled ? "configured" : "not configured"}</span>
    `;
    integrationList.append(item);
  });
}

function urlBase64ToUint8Array(value) {
  const padding = "=".repeat((4 - (value.length % 4)) % 4);
  const base64 = `${value}${padding}`.replace(/-/g, "+").replace(/_/g, "/");
  const raw = atob(base64);
  return Uint8Array.from(raw, (character) => character.charCodeAt(0));
}

function notificationBrowserSupported() {
  return "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
}

function updateNotificationBadge(count) {
  const badge = byId("notification-badge");
  badge.textContent = count > 99 ? "99+" : String(count);
  badge.hidden = count === 0;
}

function updateNotificationControls(config, subscribed) {
  const supported = notificationBrowserSupported();
  byId("enable-notifications").hidden = subscribed;
  byId("disable-notifications").hidden = !subscribed;
  byId("enable-notifications").disabled = !supported || !config.web_push_enabled;

  let status = "Enable alerts to receive due reminders and task results on this device.";
  if (!supported) {
    status = "This browser does not support Web Push. Alerts remain available in this view.";
  } else if (!config.web_push_enabled) {
    status = "Server Web Push is not configured. Alerts remain available in this view.";
  } else if (Notification.permission === "denied") {
    status = "Notification permission is blocked for this site. Allow it in browser settings.";
  } else if (subscribed) {
    status = "Push alerts are enabled on this device.";
  }
  byId("notification-status").textContent = status;
}

function renderNotifications(notifications) {
  const list = byId("notification-list");
  list.innerHTML = "";
  if (notifications.length === 0) {
    list.innerHTML = '<div class="muted">No alerts yet.</div>';
    return;
  }

  notifications.forEach((notification) => {
    const title = notification.payload?.title || notification.type;
    const body = notification.payload?.body || "";
    const date = new Date(notification.created_at).toLocaleString();
    const item = document.createElement("div");
    item.className = "list-item";
    item.innerHTML = `
      <span>
        <strong>${escapeHtml(title)}</strong><br />
        <span class="muted">${escapeHtml(date)} · ${escapeHtml(notification.type)} · ${notification.read_at ? "read" : "unread"}</span>
        ${body ? `<br />${escapeHtml(body)}` : ""}
      </span>
      <span class="top-actions">
        ${notification.read_at ? "" : `<button class="ghost" data-notification-read="${escapeHtml(notification.id)}" type="button">Mark read</button>`}
        <button class="ghost" data-notification-delete="${escapeHtml(notification.id)}" type="button">Dismiss</button>
      </span>
    `;
    list.append(item);
  });
}

async function loadNotificationSummary() {
  const count = await api("/notifications/unread-count");
  updateNotificationBadge(count.count);
  return count.count;
}

async function loadNotifications() {
  const [config, notifications, count, subscriptions] = await Promise.all([
    api("/notifications/config"),
    api("/notifications"),
    api("/notifications/unread-count"),
    api("/notifications/subscriptions"),
  ]);
  state.notificationConfig = config;
  state.pushSubscriptionId = subscriptions.length ? subscriptions[0].id : "";
  renderNotifications(notifications);
  updateNotificationBadge(count.count);
  updateNotificationControls(config, subscriptions.length > 0);
}

async function enablePushNotifications() {
  if (!notificationBrowserSupported()) {
    throw new Error("This browser does not support Web Push");
  }
  const permission = await Notification.requestPermission();
  if (permission !== "granted") {
    throw new Error("Notification permission was not granted");
  }
  const config = state.notificationConfig || (await api("/notifications/config"));
  if (!config.web_push_enabled || !config.vapid_public_key) {
    throw new Error("Server Web Push is not configured");
  }
  await navigator.serviceWorker.register("/sw.js");
  const registration = await navigator.serviceWorker.ready;
  const subscription = await registration.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: urlBase64ToUint8Array(config.vapid_public_key),
  });
  const saved = await api("/notifications/subscriptions", {
    method: "POST",
    body: subscription.toJSON(),
  });
  state.pushSubscriptionId = saved.id;
  toast("Push alerts enabled");
  await loadNotifications();
}

async function disablePushNotifications() {
  if ("serviceWorker" in navigator) {
    const registration = await navigator.serviceWorker.ready;
    const subscription = await registration.pushManager.getSubscription();
    if (subscription) await subscription.unsubscribe();
  }
  if (state.pushSubscriptionId) {
    await api(`/notifications/subscriptions/${state.pushSubscriptionId}`, { method: "DELETE" });
  }
  state.pushSubscriptionId = "";
  toast("Push alerts disabled");
  await loadNotifications();
}

function renderWorkflowDeviceOptions() {
  const select = byId("workflow-device");
  const previous = select.value;
  select.innerHTML = "";
  if (state.devices.length === 0) {
    select.innerHTML = '<option value="">No devices registered</option>';
    return;
  }
  state.devices.forEach((device) => {
    const option = document.createElement("option");
    option.value = device.id;
    option.textContent = `${device.name} (${device.status})`;
    select.append(option);
  });
  if (previous && state.devices.some((device) => device.id === previous)) select.value = previous;
}

function renderWorkflows(workflows) {
  const list = byId("workflow-list");
  list.innerHTML = "";
  if (workflows.length === 0) {
    list.innerHTML = '<div class="muted">No workflows scheduled.</div>';
    return;
  }

  workflows.forEach((workflow) => {
    const item = document.createElement("div");
    item.className = "list-item";
    item.innerHTML = `
      <span>
        <strong>${escapeHtml(workflow.name)}</strong><br />
        <span class="muted">
          ${escapeHtml(workflow.enabled ? "enabled" : "disabled")} ·
          every ${escapeHtml(String(workflow.interval_seconds))}s ·
          ${escapeHtml(workflow.condition)} ·
          ${escapeHtml(String(workflow.run_count))}/${escapeHtml(String(workflow.max_runs))} runs
        </span>
        <br /><span class="muted">
          Next: ${escapeHtml(workflow.next_run_at ? new Date(workflow.next_run_at).toLocaleString() : "never")}
          ${workflow.last_status ? ` · Last: ${escapeHtml(workflow.last_status)}` : ""}
        </span>
      </span>
      <span class="top-actions">
        <button class="ghost" data-workflow-toggle="${escapeHtml(workflow.id)}" data-enabled="${workflow.enabled ? "true" : "false"}" type="button">
          ${workflow.enabled ? "Disable" : "Enable"}
        </button>
        <button class="ghost" data-workflow-delete="${escapeHtml(workflow.id)}" type="button">Delete</button>
      </span>
    `;
    list.append(item);
  });
}

async function loadWorkflows() {
  const workflows = await api("/workflows");
  state.workflows = workflows;
  renderWorkflowDeviceOptions();
  renderWorkflows(workflows);
}

async function createWorkflow(event) {
  event.preventDefault();
  const deviceId = byId("workflow-device").value;
  if (!deviceId) throw new Error("Register a device before scheduling a workflow");
  const interval = Number(byId("workflow-interval").value);
  await api("/workflows", {
    method: "POST",
    body: {
      name: byId("workflow-name").value.trim(),
      plan: {
        target_device_id: deviceId,
        steps: [{ tool: "system.metrics", arguments: {} }],
        risk: "READ_ONLY",
        requires_approval: false,
      },
      interval_seconds: interval,
      max_runs: 10,
      max_retries: 1,
      condition: "ON_FAILURE",
      auto_dispatch: true,
    },
  });
  toast("Workflow scheduled");
  await loadWorkflows();
}

async function handleWorkflowAction(event) {
  const toggle = event.target.closest("button[data-workflow-toggle]");
  const remove = event.target.closest("button[data-workflow-delete]");
  if (!toggle && !remove) return;
  try {
    if (toggle) {
      const action = toggle.dataset.enabled === "true" ? "disable" : "enable";
      await api(`/workflows/${toggle.dataset.workflowToggle}/${action}`, { method: "POST" });
    } else {
      await api(`/workflows/${remove.dataset.workflowDelete}`, { method: "DELETE" });
    }
    await loadWorkflows();
  } catch (error) {
    toast(error.message, true);
  }
}

async function loadAll() {
  await Promise.allSettled([
    loadConversations(),
    loadDevices().then(loadWorkflows),
    loadTasks(),
    loadNotifications(),
    loadStatus(),
  ]);
}

byId("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  byId("login-error").textContent = "";
  try {
    state.apiBase = normalizeApiBase(byId("api-base").value);
  } catch (error) {
    byId("login-error").textContent = error.message;
    return;
  }
  sessionStorage.setItem("beastApiBase", state.apiBase);
  try {
    const response = await api("/auth/login", {
      method: "POST",
      body: {
        username: byId("username").value.trim(),
        password: byId("password").value,
      },
    });
    state.token = response.access_token;
    sessionStorage.setItem("beastToken", state.token);
    byId("password").value = "";
    showApp();
    await loadAll();
  } catch (error) {
    byId("login-error").textContent = error.message;
  }
});

byId("logout").addEventListener("click", () => {
  sessionStorage.removeItem("beastToken");
  state.token = "";
  state.pushSubscriptionId = "";
  updateNotificationBadge(0);
  showLogin();
});

document.querySelectorAll(".nav-button").forEach((button) => {
  button.addEventListener("click", () => setView(button.dataset.view));
});

byId("new-conversation").addEventListener("click", () => {
  newConversation().catch((error) => toast(error.message, true));
});

byId("conversation-select").addEventListener("change", (event) => {
  selectConversation(event.target.value).catch((error) => toast(error.message, true));
});

byId("message-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = byId("message-input");
  const content = input.value.trim();
  if (!content) return;
  input.value = "";
  try {
    await sendMessage(content);
  } catch (error) {
    input.value = content;
    toast(error.message, true);
  }
});

byId("device-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await api("/devices", {
      method: "POST",
      body: {
        name: byId("device-name").value.trim(),
        os: byId("device-os").value.trim() || "Windows",
      },
    });
    event.target.reset();
    byId("device-os").value = "Windows";
    await loadDevices();
    toast("Device registered");
  } catch (error) {
    toast(error.message, true);
  }
});

byId("issue-code").addEventListener("click", async () => {
  try {
    const result = await api("/devices/enrolment-codes", { method: "POST" });
    const output = byId("enrolment-result");
    output.textContent = `One-time code: ${result.code}\nExpires: ${result.expires_at}\n\nSet BEAST_ENROL_CODE on the agent machine. Do not share this code.`;
    output.hidden = false;
  } catch (error) {
    toast(error.message, true);
  }
});

byId("device-list").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-action]");
  if (!button) return;
  const deviceId = button.dataset.deviceId;
  try {
    if (button.dataset.action === "roots") await loadRoots(deviceId);
    else {
      await api(`/devices/${deviceId}/${button.dataset.action}`, { method: "POST" });
      await loadDevices();
      toast(`Device ${button.dataset.action}d`);
    }
  } catch (error) {
    toast(error.message, true);
  }
});

byId("device-list").addEventListener("submit", async (event) => {
  const form = event.target.closest("form.root-form");
  if (!form) return;
  event.preventDefault();
  const data = new FormData(form);
  try {
    await api(`/devices/${form.dataset.deviceId}/roots`, {
      method: "POST",
      body: { label: data.get("label"), path: data.get("path") },
    });
    await loadRoots(form.dataset.deviceId);
    toast("Root approved");
  } catch (error) {
    toast(error.message, true);
  }
});

byId("task-list").addEventListener("click", (event) => {
  const button = event.target.closest("button[data-task-id]");
  if (button) selectTask(button.dataset.taskId).catch((error) => toast(error.message, true));
});

byId("task-detail").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-action]");
  if (!button) return;
  try {
    await taskAction(button.dataset.action);
  } catch (error) {
    toast(error.message, true);
  }
});

byId("refresh-tasks").addEventListener("click", () => {
  loadTasks().catch((error) => toast(error.message, true));
});

byId("refresh-memories").addEventListener("click", () => {
  loadKnowledge().catch((error) => toast(error.message, true));
});

byId("refresh-documents").addEventListener("click", () => {
  loadKnowledge().catch((error) => toast(error.message, true));
});

byId("memory-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await api("/memories", {
      method: "POST",
      body: {
        category: byId("memory-category").value,
        content: byId("memory-content").value.trim(),
      },
    });
    byId("memory-content").value = "";
    await loadKnowledge();
    toast("Memory saved");
  } catch (error) {
    toast(error.message, true);
  }
});

byId("document-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await api("/documents", {
      method: "POST",
      body: {
        source_ref: byId("document-name").value.trim(),
        text: byId("document-text").value,
      },
    });
    byId("document-name").value = "";
    byId("document-text").value = "";
    await loadKnowledge();
    toast("Document indexed");
  } catch (error) {
    toast(error.message, true);
  }
});

byId("document-upload-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = byId("document-file");
  const file = input.files?.[0];
  if (!file) return;
  const form = new FormData();
  form.append("file", file);
  try {
    await api("/documents/upload", { method: "POST", body: form });
    input.value = "";
    await loadKnowledge();
    toast("Document uploaded and indexed");
  } catch (error) {
    toast(error.message, true);
  }
});

byId("knowledge-search-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const query = byId("knowledge-query").value.trim();
  if (!query) return;
  try {
    await searchKnowledge(query);
  } catch (error) {
    toast(error.message, true);
  }
});

byId("memory-list").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-memory-id]");
  if (!button) return;
  try {
    await api(`/memories/${button.dataset.memoryId}`, { method: "DELETE" });
    await loadKnowledge();
    toast("Memory deleted");
  } catch (error) {
    toast(error.message, true);
  }
});

byId("document-list").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-document-id]");
  if (!button) return;
  try {
    await api(`/documents/${button.dataset.documentId}`, { method: "DELETE" });
    await loadKnowledge();
    toast("Document and derived chunks deleted");
  } catch (error) {
    toast(error.message, true);
  }
});

byId("enable-notifications").addEventListener("click", () => {
  enablePushNotifications().catch((error) => toast(error.message, true));
});

byId("disable-notifications").addEventListener("click", () => {
  disablePushNotifications().catch((error) => toast(error.message, true));
});

byId("refresh-notifications").addEventListener("click", () => {
  loadNotifications().catch((error) => toast(error.message, true));
});

byId("read-all-notifications").addEventListener("click", () => {
  api("/notifications/read-all", { method: "POST" })
    .then(() => loadNotifications())
    .catch((error) => toast(error.message, true));
});

byId("notification-list").addEventListener("click", async (event) => {
  const readButton = event.target.closest("button[data-notification-read]");
  const deleteButton = event.target.closest("button[data-notification-delete]");
  if (!readButton && !deleteButton) return;
  try {
    if (readButton) {
      await api(`/notifications/${readButton.dataset.notificationRead}/read`, {
        method: "POST",
      });
    } else {
      await api(`/notifications/${deleteButton.dataset.notificationDelete}`, {
        method: "DELETE",
      });
    }
    await loadNotifications();
  } catch (error) {
    toast(error.message, true);
  }
});

byId("toggle-automation").addEventListener("click", () => {
  const paused = Boolean(state.controls && state.controls.automation_paused);
  setAutomationPaused(!paused).catch((error) => toast(error.message, true));
});

byId("save-disabled-categories").addEventListener("click", () => {
  saveDisabledCategories().catch((error) => toast(error.message, true));
});

byId("refresh-workflows").addEventListener("click", () => {
  loadWorkflows().catch((error) => toast(error.message, true));
});

byId("workflow-form").addEventListener("submit", (event) => {
  createWorkflow(event).catch((error) => toast(error.message, true));
});

byId("workflow-list").addEventListener("click", (event) => {
  handleWorkflowAction(event).catch((error) => toast(error.message, true));
});

byId("refresh-notes").addEventListener("click", () => {
  loadProductivity().catch((error) => toast(error.message, true));
});

byId("refresh-reminders").addEventListener("click", () => {
  loadProductivity().catch((error) => toast(error.message, true));
});

byId("note-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await api("/notes", {
      method: "POST",
      body: {
        title: byId("note-title").value.trim(),
        content: byId("note-content").value.trim(),
      },
    });
    byId("note-title").value = "";
    byId("note-content").value = "";
    await loadProductivity();
    toast("Note saved");
  } catch (error) {
    toast(error.message, true);
  }
});

byId("reminder-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await api("/reminders", {
      method: "POST",
      body: {
        title: byId("reminder-title").value.trim(),
        due_at: new Date(byId("reminder-due").value).toISOString(),
        body: byId("reminder-body").value.trim() || null,
      },
    });
    byId("reminder-title").value = "";
    byId("reminder-body").value = "";
    await loadProductivity();
    toast("Reminder added");
  } catch (error) {
    toast(error.message, true);
  }
});

byId("note-list").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-note-id]");
  if (!button) return;
  try {
    await api(`/notes/${button.dataset.noteId}`, { method: "DELETE" });
    await loadProductivity();
    toast("Note deleted");
  } catch (error) {
    toast(error.message, true);
  }
});

byId("reminder-list").addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-complete-id], button[data-cancel-id]");
  if (!button) return;
  const action = button.dataset.completeId ? "complete" : "cancel";
  const id = button.dataset.completeId || button.dataset.cancelId;
  try {
    await api(`/reminders/${id}/${action}`, { method: "POST" });
    await loadProductivity();
    toast(`Reminder ${action === "complete" ? "completed" : "cancelled"}`);
  } catch (error) {
    toast(error.message, true);
  }
});

byId("voice-toggle").addEventListener("click", toggleVoice);

byId("speak-toggle").addEventListener("click", () => {
  state.speakEnabled = !state.speakEnabled;
  byId("speak-toggle").textContent = `Speak: ${state.speakEnabled ? "on" : "off"}`;
  if (!state.speakEnabled && "speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
  byId("stop-speech").hidden = true;
});

byId("stop-speech").addEventListener("click", () => {
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  byId("stop-speech").hidden = true;
});

byId("api-base").value = state.apiBase;

if (
  "serviceWorker" in navigator &&
  (location.protocol === "https:" || LOCAL_HTTP_HOSTS.has(location.hostname.toLowerCase()))
) {
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  });
}

if (state.token) {
  showApp();
  loadAll().catch((error) => toast(error.message, true));
} else {
  showLogin();
}

setInterval(() => {
  if (!state.token) return;
  if (byId("view-notifications").hidden) {
    loadNotificationSummary().catch(() => {});
  } else {
    loadNotifications().catch(() => {});
  }
  if (!byId("view-workflows").hidden) loadWorkflows().catch(() => {});
  if (!byId("view-tasks").hidden) {
    loadTasks().catch(() => {});
    if (state.taskId) selectTask(state.taskId).catch(() => {});
  }
}, 10000);

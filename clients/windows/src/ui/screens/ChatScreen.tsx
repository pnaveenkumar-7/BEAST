import type {
  ChatResponse,
  ConversationDetailResponse,
  ConversationResponse,
} from "@beast/shared/generated/api";
import { useEffect, useState } from "react";
import { conversationTitle, formatDateTime, formatJson } from "../../app/state";
import { Badge, Button, Card, EmptyState } from "../components";

export interface ChatScreenProps {
  busy: boolean;
  conversations: ConversationResponse[];
  query: string;
  selectedId: string | null;
  detail: ConversationDetailResponse | null;
  draft: string;
  streamText: string;
  streamStatus: string | null;
  streamInterrupted: boolean;
  lastEventId: string | null;
  lastChatResult: ChatResponse | null;
  onQueryChange: (value: string) => void;
  onSearch: () => void;
  onCreate: () => void;
  onSelect: (id: string) => void;
  onRename: (id: string, title: string) => void;
  onDelete: (id: string) => void;
  onDraftChange: (value: string) => void;
  onSend: () => void;
  onCancel: () => void;
  onRetry: () => void;
}

function roleTone(role: string): "ok" | "warn" | "danger" | "neutral" {
  if (role === "assistant") return "ok";
  if (role === "user") return "warn";
  return "neutral";
}

export function ChatScreen({
  busy,
  conversations,
  query,
  selectedId,
  detail,
  draft,
  streamText,
  streamStatus,
  streamInterrupted,
  lastEventId,
  lastChatResult,
  onQueryChange,
  onSearch,
  onCreate,
  onSelect,
  onRename,
  onDelete,
  onDraftChange,
  onSend,
  onCancel,
  onRetry,
}: ChatScreenProps) {
  const [titleDraft, setTitleDraft] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);

  useEffect(() => {
    setTitleDraft(detail?.title ?? "");
    setConfirmDelete(false);
  }, [detail?.id, detail?.title]);

  const proposal = lastChatResult?.proposal;
  const plan = proposal?.plan;

  return (
    <div className="screen chat-screen">
      <div className="screen-heading">
        <div>
          <h1>Chat</h1>
          <p className="muted">
            Messages stream over authenticated SSE. Plans and approvals stay on the server.
          </p>
        </div>
        <Button variant="primary" onClick={onCreate} disabled={busy}>
          New conversation
        </Button>
      </div>

      <div className="chat-layout">
        <Card title="Conversations" className="chat-sidebar">
          <div className="inline-row">
            <input
              aria-label="Search conversations"
              value={query}
              onChange={(event) => onQueryChange(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") onSearch();
              }}
              placeholder="Search titles"
            />
            <Button onClick={onSearch}>Search</Button>
          </div>
          {conversations.length === 0 ? (
            <EmptyState title="No conversations" detail="Create one to start a server-planned request." />
          ) : (
            <ul className="conversation-list">
              {conversations.map((conversation) => (
                <li key={conversation.id}>
                  <button
                    type="button"
                    className={`conversation-row ${selectedId === conversation.id ? "selected" : ""}`}
                    onClick={() => onSelect(conversation.id)}
                  >
                    <span>{conversationTitle(conversation)}</span>
                    <span className="muted small">{formatDateTime(conversation.updated_at)}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <div className="chat-main">
          {selectedId === null ? (
            <Card>
              <EmptyState
                title="Select or create a conversation"
                detail="BEAST will plan against registered tools; nothing executes from client-generated commands."
              />
            </Card>
          ) : (
            <>
              <Card
                title={detail ? conversationTitle(detail) : "Conversation"}
                subtitle={detail ? `Updated ${formatDateTime(detail.updated_at)}` : "Loading messages…"}
                actions={
                  <div className="inline-row wrap">
                    <input
                      aria-label="Conversation title"
                      value={titleDraft}
                      onChange={(event) => setTitleDraft(event.target.value)}
                    />
                    <Button
                      onClick={() => onRename(selectedId, titleDraft)}
                      disabled={busy || titleDraft.trim() === ""}
                    >
                      Rename
                    </Button>
                    {confirmDelete ? (
                      <>
                        <Button variant="danger" onClick={() => onDelete(selectedId)}>
                          Confirm delete
                        </Button>
                        <Button variant="ghost" onClick={() => setConfirmDelete(false)}>
                          Keep
                        </Button>
                      </>
                    ) : (
                      <Button variant="ghost" onClick={() => setConfirmDelete(true)}>
                        Delete
                      </Button>
                    )}
                  </div>
                }
              >
                <div className="message-list" aria-label="Messages">
                  {(detail?.messages ?? []).length === 0 && streamText === "" ? (
                    <EmptyState title="No messages yet" detail="Describe the outcome you want. The server decides if and how it can happen." />
                  ) : (
                    <>
                      {detail?.messages.map((message) => (
                        <article key={message.id} className={`message message-${message.role}`}>
                          <header>
                            <Badge tone={roleTone(message.role)}>{message.role}</Badge>
                            <span className="muted small">
                              {formatDateTime(message.created_at)}
                              {message.model ? ` · ${message.model}` : ""}
                            </span>
                          </header>
                          <p>{message.content}</p>
                        </article>
                      ))}
                      {streamText !== "" && (
                        <article className="message message-assistant streaming">
                          <header>
                            <Badge tone="ok">assistant</Badge>
                            <span className="muted small">Streaming{streamStatus ? ` · ${streamStatus}` : ""}</span>
                          </header>
                          <p>{streamText}</p>
                        </article>
                      )}
                    </>
                  )}
                </div>

                {streamStatus && streamText === "" && (
                  <p className="muted small" role="status">
                    Stream status: {streamStatus}
                    {lastEventId ? ` · last event ${lastEventId}` : ""}
                  </p>
                )}
                {streamInterrupted && (
                  <div className="notice notice-error" role="alert">
                    <span>The stream was interrupted. Reconnect to resume or send a new message.</span>
                    <Button variant="ghost" onClick={onRetry}>
                      Reconnect
                    </Button>
                  </div>
                )}

                <div className="composer">
                  <textarea
                    aria-label="Message"
                    value={draft}
                    onChange={(event) => onDraftChange(event.target.value)}
                    onKeyDown={(event) => {
                      if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
                        event.preventDefault();
                        onSend();
                      }
                    }}
                    rows={4}
                    placeholder="Ask BEAST to plan an action… (Ctrl+Enter sends)"
                    disabled={busy}
                  />
                  <div className="inline-row">
                    <Button
                      variant="primary"
                      onClick={onSend}
                      disabled={busy || draft.trim() === ""}
                    >
                      {busy ? "Working…" : "Send"}
                    </Button>
                    <Button variant="ghost" onClick={onCancel} disabled={!busy}>
                      Cancel stream
                    </Button>
                    <span className="muted small">Messages never appear in a URL.</span>
                  </div>
                </div>
              </Card>

              {proposal && (
                <Card title="Server proposal" subtitle={proposal.message}>
                  {proposal.warnings && proposal.warnings.length > 0 && (
                    <ul className="warning-list">
                      {proposal.warnings.map((warning) => (
                        <li key={warning}>{warning}</li>
                      ))}
                    </ul>
                  )}
                  {plan ? (
                    <>
                      <div className="plan-meta">
                        <Badge tone={plan.requires_approval ? "warn" : "neutral"}>
                          {plan.requires_approval ? "Approval required" : "No approval flag"}
                        </Badge>
                        <span className="muted small">Risk: {plan.risk}</span>
                        <span className="muted small">Target: {plan.target_device_id}</span>
                        {plan.plan_version !== undefined && (
                          <span className="muted small">Plan v{plan.plan_version}</span>
                        )}
                      </div>
                      <ol className="step-list">
                        {plan.steps.map((step, index) => (
                          <li key={`${step.tool}-${index}`}>
                            <strong>{step.tool}</strong>
                            <pre className="json-block small">{formatJson(step.arguments)}</pre>
                          </li>
                        ))}
                      </ol>
                    </>
                  ) : (
                    <EmptyState title="No executable plan" detail="This response did not produce a plan." />
                  )}
                  {proposal.preview_operations && proposal.preview_operations.length > 0 && (
                    <details>
                      <summary>Preview operations ({proposal.preview_operations.length})</summary>
                      <pre className="json-block">{formatJson(proposal.preview_operations)}</pre>
                    </details>
                  )}
                  <p className="muted small">
                    Approval is bound to the server's exact plan hash; use Tasks to review and decide.
                  </p>
                </Card>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}

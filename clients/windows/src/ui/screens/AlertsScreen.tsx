import type { NotificationResponse } from "@beast/shared/generated/api";
import { notificationText } from "../../app/models";
import { formatDateTime } from "../../app/state";
import { Badge, Button, Card, EmptyState } from "../components";

export interface AlertsScreenProps {
  notifications: NotificationResponse[];
  unreadCount: number;
  unreadOnly: boolean;
  busy: boolean;
  onRefresh: () => void;
  onSetUnreadOnly: (unreadOnly: boolean) => void;
  onMarkRead: (id: string) => void;
  onMarkAllRead: () => void;
  onSelect: (item: NotificationResponse) => void;
}

export function AlertsScreen({
  notifications,
  unreadCount,
  unreadOnly,
  busy,
  onRefresh,
  onSetUnreadOnly,
  onMarkRead,
  onMarkAllRead,
  onSelect,
}: AlertsScreenProps) {
  return (
    <div className="screen">
      <div className="screen-heading">
        <div>
          <h1>Alerts</h1>
          <p className="muted">
            Owner-scoped notifications from the server. Running-app notifications appear through Windows only when allowed;
            this list always remains authoritative.
          </p>
        </div>
        <div className="inline-row">
          <Badge tone={unreadCount > 0 ? "warn" : "ok"}>{unreadCount} unread</Badge>
          <Button onClick={onRefresh} disabled={busy}>
            Refresh
          </Button>
        </div>
      </div>

      <Card
        title="Notifications"
        actions={
          <div className="inline-row wrap">
            <Button variant="ghost" onClick={() => onSetUnreadOnly(!unreadOnly)} disabled={busy}>
              {unreadOnly ? "Show all" : "Unread only"}
            </Button>
            <Button variant="ghost" onClick={onMarkAllRead} disabled={busy || unreadCount === 0}>
              Mark all read
            </Button>
          </div>
        }
      >
        {notifications.length === 0 ? (
          <EmptyState
            title="No notifications in this view"
            detail={unreadOnly ? "Everything is read." : "The server has not recorded any notifications."}
          />
        ) : (
          <ul className="row-list">
            {notifications.map((item) => {
              const text = notificationText(item);
              const unread = item.read_at === null;
              return (
                <li key={item.id}>
                  <div className="notification-row">
                    <button type="button" className="notification-main" onClick={() => onSelect(item)}>
                      <span className="inline-row">
                        <Badge tone={unread ? "warn" : "neutral"}>{unread ? "UNREAD" : "READ"}</Badge>
                        <span className="muted small">{item.type}</span>
                      </span>
                      <strong>{text.title}</strong>
                      {text.body !== "" && <span className="muted">{text.body}</span>}
                      <span className="muted small">
                        {formatDateTime(item.created_at)}
                        {item.source_id ? ` · source ${item.source_id.slice(0, 8)}` : ""}
                      </span>
                    </button>
                    <Button
                      variant="ghost"
                      onClick={() => onMarkRead(item.id)}
                      disabled={busy || !unread}
                      aria-label={`Mark ${text.title} read`}
                    >
                      Read
                    </Button>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </Card>
    </div>
  );
}

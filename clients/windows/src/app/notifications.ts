import {
  isPermissionGranted,
  requestPermission,
  sendNotification,
} from "@tauri-apps/plugin-notification";
import type { NotificationResponse } from "@beast/shared/generated/api";
import { notificationText } from "./models";

/** True when the user has allowed (or now allows) native Windows notifications. */
export async function ensureNotificationPermission(): Promise<boolean> {
  try {
    if (await isPermissionGranted()) return true;
    return (await requestPermission()) === "granted";
  } catch {
    return false;
  }
}

/** A running-app notification. The closed-app/tray strategy is deliberately deferred to P10. */
export async function showNativeNotification(title: string, body: string): Promise<void> {
  try {
    sendNotification({ title, body });
  } catch {
    // Notifications are best effort; the in-app Alerts view remains authoritative.
  }
}

/** Unread items not seen in the previous poll, used to avoid duplicate notifications. */
export function newUnreadNotifications(
  previousIds: ReadonlySet<string>,
  items: readonly NotificationResponse[],
): NotificationResponse[] {
  return items.filter((item) => item.read_at === null && !previousIds.has(item.id));
}

export function notifyNewUnread(items: readonly NotificationResponse[]): void {
  for (const item of items) {
    const text = notificationText(item);
    void showNativeNotification(text.title, text.body);
  }
}

import { eq } from "drizzle-orm";
import { sendNotification, setVapidDetails, WebPushError } from "web-push";
import { db } from "../../db";
import { notices, pushSubscriptions } from "../../db/schema";

const VAPID_PUBLIC_KEY = process.env.VAPID_PUBLIC_KEY;
const VAPID_PRIVATE_KEY = process.env.VAPID_PRIVATE_KEY;
const VAPID_SUBJECT = process.env.VAPID_SUBJECT ?? "mailto:admin@loksewa.net";

let vapidConfigured = false;
function ensureVapid() {
  if (vapidConfigured) return true;
  if (!VAPID_PUBLIC_KEY || !VAPID_PRIVATE_KEY) {
    console.warn("[send-push] VAPID keys not set — skipping push.");
    return false;
  }
  setVapidDetails(VAPID_SUBJECT, VAPID_PUBLIC_KEY, VAPID_PRIVATE_KEY);
  vapidConfigured = true;
  return true;
}

/**
 * Sends a push notification for a just-published notice to every stored
 * subscription. Only called after admin approval (PLAN.md §2 decision 7 —
 * nothing reaches a user before a human has reviewed it).
 */
export async function runSendPush(noticeId: string) {
  if (!ensureVapid()) return;

  const [notice] = await db
    .select()
    .from(notices)
    .where(eq(notices.id, noticeId));
  if (!notice || notice.status !== "published") {
    console.warn(
      `[send-push] notice ${noticeId} not found or not published — skipping`,
    );
    return;
  }

  const subscriptions = await db.select().from(pushSubscriptions);

  let sent = 0;
  let pruned = 0;
  for (const sub of subscriptions) {
    const title = sub.locale === "en" ? "loksewa.net" : "लोकसेवा.net";
    const body =
      sub.locale === "en"
        ? notice.summaryEn ?? notice.titleNe
        : notice.summaryNe ?? notice.titleNe;

    try {
      await sendNotification(
        {
          endpoint: sub.endpoint,
          keys: { p256dh: sub.p256dh, auth: sub.auth },
        },
        JSON.stringify({ title, body, url: `/${sub.locale}/notice/${notice.slug}` }),
      );
      sent++;
    } catch (err) {
      if (err instanceof WebPushError && (err.statusCode === 404 || err.statusCode === 410)) {
        // Subscription is gone (browser unsubscribed, data cleared, etc.)
        await db.delete(pushSubscriptions).where(eq(pushSubscriptions.id, sub.id));
        pruned++;
      } else {
        console.warn(`[send-push] failed for subscription ${sub.id}:`, (err as Error).message);
      }
    }
  }

  return { sent, pruned, total: subscriptions.length };
}

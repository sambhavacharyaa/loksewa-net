"use client";

import { useEffect, useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import { Bell, BellOff } from "lucide-react";
import { cn } from "@/lib/utils";

const VAPID_PUBLIC_KEY = process.env.NEXT_PUBLIC_VAPID_PUBLIC_KEY;

function urlBase64ToUint8Array(base64String: string): Uint8Array<ArrayBuffer> {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const raw = atob(base64);
  const output = new Uint8Array(new ArrayBuffer(raw.length));
  for (let i = 0; i < raw.length; i++) output[i] = raw.charCodeAt(i);
  return output;
}

type Status = "idle" | "subscribing" | "subscribed" | "unsupported" | "error";

export function PushSubscribeButton({ className }: { className?: string }) {
  const locale = useLocale();
  const t = useTranslations("home");
  // Same bug class as the theme toggle's hydration mismatch (see its
  // comment): checking `typeof window` in a lazy initializer meant the
  // server (always "unsupported") and the client's first render (real
  // feature detection) could disagree, which is an actual hydration
  // crash, not a cosmetic one. Start from the value the server used —
  // visible — and correct it after mount if the browser genuinely lacks
  // support.
  const [status, setStatus] = useState<Status>("idle");

  useEffect(() => {
    if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- feature detection has to happen post-mount, same as the theme toggle
      setStatus("unsupported");
    }
  }, []);

  async function subscribe() {
    if (!VAPID_PUBLIC_KEY) {
      console.warn("NEXT_PUBLIC_VAPID_PUBLIC_KEY is not set.");
      setStatus("error");
      return;
    }
    setStatus("subscribing");
    try {
      const registration = await navigator.serviceWorker.register("/sw.js");
      const permission = await Notification.requestPermission();
      if (permission !== "granted") {
        setStatus("idle");
        return;
      }

      const subscription = await registration.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: urlBase64ToUint8Array(VAPID_PUBLIC_KEY),
      });

      const json = subscription.toJSON();
      await fetch("/api/push/subscribe", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          endpoint: json.endpoint,
          keys: json.keys,
          locale,
        }),
      });

      setStatus("subscribed");
    } catch (err) {
      console.error("Push subscribe failed:", err);
      setStatus("error");
    }
  }

  if (status === "unsupported") return null;

  return (
    <button
      type="button"
      onClick={subscribe}
      disabled={status === "subscribing" || status === "subscribed"}
      className={cn(
        "inline-flex items-center gap-1.5 rounded-md border border-border bg-surface px-3 py-1.5 text-xs font-medium text-foreground transition-colors hover:bg-surface-2 disabled:opacity-60",
        className,
      )}
    >
      {status === "subscribed" ? (
        <>
          <Bell className="h-3.5 w-3.5" />
          {t("notifyEnabled")}
        </>
      ) : (
        <>
          <BellOff className="h-3.5 w-3.5" />
          {t("notifyMe")}
        </>
      )}
    </button>
  );
}

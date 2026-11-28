"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { createCommentAction } from "@/app/[locale]/p/actions";

export function CommentForm({
  postId,
  parentCommentId = null,
}: {
  postId: string;
  parentCommentId?: string | null;
}) {
  const t = useTranslations("community");
  const router = useRouter();
  const [body, setBody] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function submit() {
    if (!body.trim()) return;
    setSubmitting(true);
    try {
      await createCommentAction({ postId, parentCommentId, body: body.trim() });
      setBody("");
      router.refresh();
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <textarea
        value={body}
        onChange={(e) => setBody(e.target.value)}
        placeholder={t("writeComment")}
        rows={2}
        className="rounded-md border border-border bg-surface p-2 text-sm"
      />
      <button
        type="button"
        onClick={submit}
        disabled={submitting || !body.trim()}
        className="self-start rounded-md bg-primary px-3 py-1.5 text-xs font-medium text-primary-foreground disabled:opacity-50"
      >
        {t("submit")}
      </button>
    </div>
  );
}

"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";
import { CommentForm } from "./comment-form";

/**
 * A comment's reply box was previously always visible, directly under the
 * comment with no label — indistinguishable from the page's main
 * "new comment" box right above it. Found by actually looking at a
 * rendered page, not by reading the code. Collapsed behind a "Reply"
 * link, like any ordinary comment thread.
 */
export function ReplyToggle({
  postId,
  parentCommentId,
}: {
  postId: string;
  parentCommentId: string;
}) {
  const t = useTranslations("community");
  const [open, setOpen] = useState(false);

  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="text-xs text-primary"
      >
        {t("reply")}
      </button>
    );
  }

  return <CommentForm postId={postId} parentCommentId={parentCommentId} />;
}

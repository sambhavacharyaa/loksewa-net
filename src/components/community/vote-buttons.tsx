"use client";

import { useState } from "react";
import { ChevronUp, ChevronDown } from "lucide-react";
import { cn } from "@/lib/utils";
import { votePost, voteComment } from "@/app/[locale]/p/actions";

export function VoteButtons({
  type,
  id,
  initialScore,
}: {
  type: "post" | "comment";
  id: string;
  initialScore: number;
}) {
  const [score, setScore] = useState(initialScore);
  const [pending, setPending] = useState(false);

  async function vote(value: 1 | -1) {
    setPending(true);
    try {
      const next = await (type === "post" ? votePost(id, value) : voteComment(id, value));
      setScore(next);
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="flex items-center gap-1 text-muted">
      <button
        type="button"
        onClick={() => vote(1)}
        disabled={pending}
        className="rounded hover:bg-surface-2 hover:text-primary disabled:opacity-50"
        aria-label="Upvote"
      >
        <ChevronUp className="h-4 w-4" />
      </button>
      <span className={cn("w-6 text-center text-xs font-medium tabular-nums", score !== 0 && "text-foreground")}>
        {score}
      </span>
      <button
        type="button"
        onClick={() => vote(-1)}
        disabled={pending}
        className="rounded hover:bg-surface-2 hover:text-official disabled:opacity-50"
        aria-label="Downvote"
      >
        <ChevronDown className="h-4 w-4" />
      </button>
    </div>
  );
}

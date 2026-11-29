"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { addQuestionsAction } from "../actions";

type Candidate = { id: string; stemNe: string; chapterNe: string; alreadyAdded: boolean };

export function AddQuestionsForm({
  mockTestId,
  candidates,
}: {
  mockTestId: string;
  candidates: Candidate[];
}) {
  const router = useRouter();
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [submitting, setSubmitting] = useState(false);

  function toggle(id: string) {
    setSelected((s) => {
      const next = new Set(s);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  async function submit() {
    if (selected.size === 0) return;
    setSubmitting(true);
    try {
      await addQuestionsAction(mockTestId, [...selected]);
      setSelected(new Set());
      router.refresh();
    } finally {
      setSubmitting(false);
    }
  }

  const available = candidates.filter((c) => !c.alreadyAdded);

  if (available.length === 0) {
    return <p className="text-sm text-muted">Every published question for this exam is already in this test.</p>;
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="flex max-h-96 flex-col gap-1 overflow-y-auto rounded-md border border-border p-2">
        {available.map((c) => (
          <label
            key={c.id}
            className="flex items-start gap-2 rounded-md p-1.5 text-sm hover:bg-surface-2"
          >
            <input
              type="checkbox"
              checked={selected.has(c.id)}
              onChange={() => toggle(c.id)}
              className="mt-0.5"
            />
            <span>
              <span lang="ne">{c.stemNe}</span>
              <span className="ml-2 text-xs text-muted">({c.chapterNe})</span>
            </span>
          </label>
        ))}
      </div>
      <button
        type="button"
        onClick={submit}
        disabled={submitting || selected.size === 0}
        className="self-start rounded-md bg-primary px-3 py-1.5 text-sm font-medium text-primary-foreground disabled:opacity-50"
      >
        {submitting ? "…" : `Add ${selected.size || ""} question${selected.size === 1 ? "" : "s"}`}
      </button>
    </div>
  );
}

"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";
import { useRouter } from "@/i18n/navigation";
import { createPostAction } from "../actions";
import type { Locale } from "@/i18n/routing";

type Exam = { id: string; titleNe: string; titleEn: string };

export function NewPostForm({ exams, locale }: { exams: Exam[]; locale: Locale }) {
  const t = useTranslations("community");
  const router = useRouter();
  const [examId, setExamId] = useState<string>("");
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function submit() {
    if (!title.trim() || !body.trim()) return;
    setSubmitting(true);
    try {
      const post = await createPostAction({
        examId: examId || null,
        title: title.trim(),
        body: body.trim(),
        locale,
      });
      router.push(`/p/${post.slug}`);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <label className="flex flex-col gap-1 text-sm">
        {t("examLabel")}
        <select
          value={examId}
          onChange={(e) => setExamId(e.target.value)}
          className="rounded-md border border-border bg-surface p-2"
        >
          <option value="">{t("general")}</option>
          {exams.map((e) => (
            <option key={e.id} value={e.id}>
              {e.titleEn} ({e.titleNe})
            </option>
          ))}
        </select>
      </label>

      <label className="flex flex-col gap-1 text-sm">
        {t("titleLabel")}
        <input
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          className="rounded-md border border-border bg-surface p-2"
        />
      </label>

      <label className="flex flex-col gap-1 text-sm">
        {t("bodyLabel")}
        <textarea
          value={body}
          onChange={(e) => setBody(e.target.value)}
          rows={6}
          className="rounded-md border border-border bg-surface p-2"
        />
      </label>

      <button
        type="button"
        onClick={submit}
        disabled={submitting || !title.trim() || !body.trim()}
        className="self-start rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground disabled:opacity-50"
      >
        {submitting ? "…" : t("publish")}
      </button>
    </div>
  );
}

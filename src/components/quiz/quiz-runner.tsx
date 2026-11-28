"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";
import { CheckCircle2, XCircle } from "lucide-react";
import { cn } from "@/lib/utils";
import { submitQuizAttempt } from "@/app/[locale]/quiz/actions";
import type { OptionKey, QuestionOption } from "@/db/schema";
import type { AttemptResult } from "@/db/quiz";

export type PublicQuestion = {
  id: string;
  stemNe: string;
  stemEn: string | null;
  options: QuestionOption[];
};

const OPTION_KEYS: OptionKey[] = ["a", "b", "c", "d"];

export function QuizRunner({
  attemptId,
  questions,
}: {
  attemptId: string;
  questions: PublicQuestion[];
}) {
  const t = useTranslations("quiz");
  const [answers, setAnswers] = useState<Record<string, OptionKey>>({});
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<AttemptResult | null>(null);

  const allAnswered = questions.every((q) => answers[q.id]);

  async function submit() {
    setSubmitting(true);
    try {
      const payload = questions.map((q) => ({
        questionId: q.id,
        chosenOptionKey: answers[q.id] ?? null,
      }));
      const r = await submitQuizAttempt(attemptId, payload);
      setResult(r);
    } finally {
      setSubmitting(false);
    }
  }

  if (result) {
    const resultByQuestion = new Map(result.results.map((r) => [r.questionId, r]));
    return (
      <div className="flex flex-col gap-4">
        <div className="rounded-xl border border-border bg-surface p-4 text-center">
          <p className="text-2xl font-semibold">
            {result.score} / {result.total}
          </p>
          <p className="text-sm text-muted">{t("score")}</p>
        </div>

        {questions.map((q, i) => {
          const r = resultByQuestion.get(q.id);
          if (!r) return null;
          return (
            <div
              key={q.id}
              className="rounded-lg border border-border bg-surface p-4"
            >
              <p className="text-sm font-medium" lang="ne">
                {i + 1}. {q.stemNe}
              </p>
              <div className="mt-2 flex flex-col gap-1">
                {q.options.map((opt) => {
                  const isChosen = r.chosenOptionKey === opt.key;
                  const isCorrectOpt = r.correctOptionKey === opt.key;
                  return (
                    <div
                      key={opt.key}
                      lang="ne"
                      className={cn(
                        "flex items-center gap-2 rounded-md px-2 py-1 text-sm",
                        isCorrectOpt && "bg-good-soft text-good",
                        isChosen && !isCorrectOpt && "bg-official-soft text-official",
                      )}
                    >
                      {isCorrectOpt ? (
                        <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                      ) : isChosen ? (
                        <XCircle className="h-3.5 w-3.5 shrink-0" />
                      ) : (
                        <span className="w-3.5 shrink-0" />
                      )}
                      {opt.textNe}
                    </div>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      {questions.map((q, i) => (
        <div
          key={q.id}
          className="rounded-lg border border-border bg-surface p-4"
        >
          <p className="text-sm font-medium" lang="ne">
            {i + 1}. {q.stemNe}
          </p>
          <div className="mt-2 flex flex-col gap-1">
            {OPTION_KEYS.map((key) => {
              const opt = q.options.find((o) => o.key === key);
              if (!opt) return null;
              return (
                <label
                  key={key}
                  className="flex items-center gap-2 rounded-md px-2 py-1.5 text-sm hover:bg-surface-2"
                >
                  <input
                    type="radio"
                    name={`q-${q.id}`}
                    value={key}
                    checked={answers[q.id] === key}
                    onChange={() => setAnswers((a) => ({ ...a, [q.id]: key }))}
                  />
                  <span lang="ne">{opt.textNe}</span>
                </label>
              );
            })}
          </div>
        </div>
      ))}

      <button
        type="button"
        onClick={submit}
        disabled={!allAnswered || submitting}
        className="self-start rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground disabled:opacity-50"
      >
        {submitting ? "…" : t("submit")}
      </button>
    </div>
  );
}

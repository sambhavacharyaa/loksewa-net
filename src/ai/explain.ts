/**
 * The Claude API half of PLAN.md §6: the permanent, trust-critical content
 * (every explanation a student will ever read) is generated once, ahead of
 * time, through the Batch API — never on a request path. See
 * scripts/generate-explanations.ts for the runner; this module is just the
 * request/response shape shared between the dry-run and batch paths.
 *
 * The human/AI boundary (PLAN.md §6c) is enforced by what this file does
 * NOT do: it never sees or decides the correct answer. The question and its
 * correct option are given to it as fact; it only writes explanatory text
 * around a fact a human already verified.
 */
import Anthropic from "@anthropic-ai/sdk";
import { zodOutputFormat } from "@anthropic-ai/sdk/helpers/zod";
import { z } from "zod";
import type { OptionKey, QuestionOption } from "@/db/schema";

export const MODEL = "claude-opus-5-5";

export const ExplanationResponseSchema = z.object({
  explanation_ne: z.string().describe("A clear explanation of the correct answer, in Nepali."),
  explanation_en: z.string().describe("The same explanation, in English."),
  simple_ne: z
    .string()
    .describe("A shorter, simpler restatement for a student who found the standard explanation hard to follow, in Nepali."),
  simple_en: z.string().describe("The same simpler restatement, in English."),
  distractors: z
    .array(
      z.object({
        option_key: z.enum(["a", "b", "c", "d"]),
        why_wrong_ne: z.string().describe("Why this option is incorrect, in Nepali. Empty string for the correct option."),
        why_wrong_en: z.string().describe("The same, in English. Empty string for the correct option."),
      }),
    )
    .length(4),
});

export type ExplanationResponse = z.infer<typeof ExplanationResponseSchema>;

/**
 * Deliberately generic — the owner's real past-paper content (and ideally,
 * eventually, human-written Nepali exemplars swapped in here) is what
 * PLAN.md §10 flags as the real lever on explanation quality. This is a
 * reasonable starting style guide, not a substitute for that review.
 */
const SYSTEM_PROMPT = `You write exam-prep explanations for Nepal Loksewa (Public Service Commission) candidates studying for the Kharidar, Nayab Subba and Adhikrit exams.

You are given a multiple-choice question, its four options, and which option is correct — verified by a human, never by you. Your job is only to explain, in both Nepali and English:
1. Why the correct answer is correct (a short, clear paragraph a student revising under time pressure can actually use — cite the relevant fact, date, article number, or rule directly rather than being vague).
2. A simpler, shorter version of that same explanation for a student who found the first one hard to follow — not just a shorter edit, but a plainer one.
3. Why each of the other three options is wrong, specifically — not just "incorrect," but what a candidate might confuse it with.

Write in natural, exam-register Nepali for the Nepali fields (not a stiff translation from English) and natural English for the English fields. Be factually precise — if you are not certain of a specific fact (an exact date, article number, or figure), say so plainly rather than inventing one with false confidence.

Respond with structured output matching the given schema. Nothing else.`;

type QuestionForExplanation = {
  id: string;
  stemNe: string;
  options: QuestionOption[];
  correctOptionKey: OptionKey;
};

function formatQuestionForPrompt(q: QuestionForExplanation): string {
  const lines = [`Question: ${q.stemNe}`];
  for (const opt of q.options) {
    lines.push(`${opt.key.toUpperCase()}) ${opt.textNe}`);
  }
  const correct = q.options.find((o) => o.key === q.correctOptionKey);
  lines.push(`Correct answer: ${q.correctOptionKey.toUpperCase()}) ${correct?.textNe ?? ""}`);
  return lines.join("\n");
}

/**
 * Builds the request params shared by the dry-run (sync `.parse()`) and
 * batch paths. `effort: "low"` — this is a writing task, not a reasoning
 * one, and Opus 5.5 cannot have thinking disabled outright, so effort is
 * the actual spend lever (PLAN.md §6a).
 *
 * No `fallbacks` here deliberately: the Batch API rejects it outright, and
 * this path runs in the background with nobody waiting on an individual
 * response, so a decline is handled by re-running that one item rather
 * than by an automatic model switch mid-request.
 */
export function buildExplanationRequest(question: QuestionForExplanation) {
  return {
    model: MODEL,
    max_tokens: 2048,
    output_config: {
      effort: "low" as const,
      format: zodOutputFormat(ExplanationResponseSchema),
    },
    system: [
      {
        type: "text" as const,
        text: SYSTEM_PROMPT,
        // The only stable, repeated block — everything else (the question)
        // varies per request, so this is the only thing worth caching.
        cache_control: { type: "ephemeral" as const },
      },
    ],
    messages: [
      { role: "user" as const, content: formatQuestionForPrompt(question) },
    ],
  };
}

export function explanationRowsFromResponse(
  questionId: string,
  parsed: ExplanationResponse,
) {
  const distractorsFor = (lang: "ne" | "en") =>
    parsed.distractors.map((d) => ({
      optionKey: d.option_key,
      whyWrong: lang === "ne" ? d.why_wrong_ne : d.why_wrong_en,
    }));

  return [
    {
      questionId,
      locale: "ne" as const,
      level: "standard" as const,
      body: parsed.explanation_ne,
      distractorNotes: distractorsFor("ne"),
      model: MODEL,
    },
    {
      questionId,
      locale: "en" as const,
      level: "standard" as const,
      body: parsed.explanation_en,
      distractorNotes: distractorsFor("en"),
      model: MODEL,
    },
    {
      questionId,
      locale: "ne" as const,
      level: "simple" as const,
      body: parsed.simple_ne,
      distractorNotes: null,
      model: MODEL,
    },
    {
      questionId,
      locale: "en" as const,
      level: "simple" as const,
      body: parsed.simple_en,
      distractorNotes: null,
      model: MODEL,
    },
  ];
}

let _client: Anthropic | null = null;
export function anthropicClient(): Anthropic {
  if (!_client) {
    if (!process.env.ANTHROPIC_API_KEY) {
      throw new Error(
        "ANTHROPIC_API_KEY is not set. See PLAN.md §11 open item 6 — this is the one thing " +
          "Phase 3 needs that nothing in the repo can supply.",
      );
    }
    _client = new Anthropic();
  }
  return _client;
}

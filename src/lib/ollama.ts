/**
 * Thin client for the background-job half of PLAN.md §6: Ollama on VPS B,
 * used only for work nobody is waiting on (notice summarise + exam-tag).
 *
 * Deliberately best-effort. OLLAMA_BASE_URL points at a private VPS B that
 * is unreachable from a laptop or CI — every call here can fail (network,
 * timeout, a model that isn't pulled yet, malformed JSON) and none of that
 * should ever block a notice from reaching the review queue. A notice
 * with no AI summary is reviewable with its raw title; a notice silently
 * stuck because a summarise call threw is the real failure mode to avoid.
 */
import { z } from "zod";

const OLLAMA_BASE_URL = process.env.OLLAMA_BASE_URL;
const OLLAMA_MODEL = process.env.OLLAMA_MODEL ?? "qwen2.5:7b-instruct-q4_K_M";

const SummarySchema = z.object({
  summary_ne: z.string(),
  summary_en: z.string(),
  // Keep this an open string array rather than a strict enum: a model that
  // invents a tag outside our three exams should fall out in the filter
  // below, not make the whole response fail validation.
  exam_tags: z.array(z.string()).default([]),
});

export type NoticeSummary = {
  summaryNe: string;
  summaryEn: string;
  examTags: string[];
};

const KNOWN_EXAM_SLUGS = new Set(["kharidar", "nayab-subba", "adhikrit"]);

const SYSTEM_PROMPT = `You summarise Nepal Public Service Commission (Loksewa) notices for exam candidates.
Given a notice title in Nepali, respond with ONLY a JSON object, no other text:
{
  "summary_ne": "one plain-Nepali sentence restating what this notice is about",
  "summary_en": "one English sentence translating the same thing",
  "exam_tags": ["kharidar", "nayab-subba", "adhikrit"]  // only the ones this notice actually relates to; empty array if none apply
}
exam_tags must only ever contain values from: "kharidar", "nayab-subba", "adhikrit".`;

/**
 * Returns null on any failure (network, timeout, bad JSON) rather than
 * throwing — callers should treat null as "no AI summary yet", not as an
 * error to retry indefinitely.
 */
export async function summarizeNotice(
  titleNe: string,
): Promise<NoticeSummary | null> {
  if (!OLLAMA_BASE_URL) {
    console.warn("[ollama] OLLAMA_BASE_URL not set — skipping summarise.");
    return null;
  }

  try {
    const res = await fetch(`${OLLAMA_BASE_URL}/api/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        model: OLLAMA_MODEL,
        stream: false,
        format: "json",
        messages: [
          { role: "system", content: SYSTEM_PROMPT },
          { role: "user", content: titleNe },
        ],
      }),
      // Background job on a CPU-only box — give it real room (PLAN.md §3:
      // 4-8 tok/s on a 7B model), but don't hang forever if VPS B is down.
      signal: AbortSignal.timeout(120_000),
    });

    if (!res.ok) {
      console.warn(`[ollama] HTTP ${res.status} from ${OLLAMA_BASE_URL}`);
      return null;
    }

    const body = (await res.json()) as { message?: { content?: string } };
    const content = body.message?.content;
    if (!content) {
      console.warn("[ollama] response had no message content");
      return null;
    }

    const parsed = SummarySchema.safeParse(JSON.parse(content));
    if (!parsed.success) {
      console.warn("[ollama] response failed schema validation:", parsed.error.message);
      return null;
    }

    return {
      summaryNe: parsed.data.summary_ne,
      summaryEn: parsed.data.summary_en,
      examTags: parsed.data.exam_tags.filter((t) => KNOWN_EXAM_SLUGS.has(t)),
    };
  } catch (err) {
    console.warn("[ollama] summarizeNotice failed:", (err as Error).message);
    return null;
  }
}

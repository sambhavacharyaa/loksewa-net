import { and, eq } from "drizzle-orm";
import { db } from "./index";
import { syllabusNodes } from "./schema";
import { slugify } from "../lib/slugify";

/**
 * Finds or creates a top-level syllabus node ("chapter") under an exam,
 * keyed by a slugified title — the same dedup pattern the Excel importer
 * uses (scripts/import-excel.ts), now shared with the admin question forms
 * so both paths produce the same chapter for the same title instead of
 * silently forking into near-duplicate nodes.
 */
export async function upsertSyllabusNode(examId: string, titleNe: string) {
  const slug = slugify(titleNe);

  const [existing] = await db
    .select()
    .from(syllabusNodes)
    .where(and(eq(syllabusNodes.examId, examId), eq(syllabusNodes.slug, slug)));
  if (existing) return existing;

  const [created] = await db
    .insert(syllabusNodes)
    .values({
      examId,
      slug,
      titleNe,
      titleEn: titleNe,
      depth: 0,
      path: examId,
    })
    .returning();
  return created;
}

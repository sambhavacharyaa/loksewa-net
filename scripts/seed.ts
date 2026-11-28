/**
 * Seeds the three launch exams (PLAN.md §2 decision 5). Idempotent — safe
 * to re-run; it upserts on the unique `slug`.
 *
 * Usage: npm run db:seed
 */
import "./env";
import { db } from "../src/db";
import { exams } from "../src/db/schema";
import { sql } from "drizzle-orm";

const EXAMS = [
  {
    slug: "kharidar",
    titleNe: "खरिदार",
    titleEn: "Kharidar",
    descriptionNe: "लोक सेवा आयोगको चौथो तहको परीक्षा।",
    descriptionEn: "Nepal PSC's 4th-level (Kharidar) examination.",
  },
  {
    slug: "nayab-subba",
    titleNe: "नायब सुब्बा",
    titleEn: "Nayab Subba",
    descriptionNe: "लोक सेवा आयोगको पाँचौं तहको परीक्षा।",
    descriptionEn: "Nepal PSC's 5th-level (Nayab Subba) examination.",
  },
  {
    slug: "adhikrit",
    titleNe: "अधिकृत",
    titleEn: "Adhikrit",
    descriptionNe: "लोक सेवा आयोगको राजपत्राङ्कित तृतीय श्रेणी अधिकृत परीक्षा।",
    descriptionEn: "Nepal PSC's Gazetted 3rd-class officer (Adhikrit) examination.",
  },
] as const;

async function main() {
  for (const exam of EXAMS) {
    await db
      .insert(exams)
      .values(exam)
      .onConflictDoUpdate({
        target: exams.slug,
        set: {
          titleNe: exam.titleNe,
          titleEn: exam.titleEn,
          descriptionNe: exam.descriptionNe,
          descriptionEn: exam.descriptionEn,
        },
      });
    console.log(`✓ ${exam.slug}`);
  }

  const [{ count }] = await db
    .select({ count: sql<number>`count(*)` })
    .from(exams);
  console.log(`\nexams table now has ${count} row(s).`);
  process.exit(0);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});

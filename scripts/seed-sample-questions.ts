/**
 * Local dev helper: inserts a handful of real (if generic) Nepal GK
 * questions so the quiz engine has something to run against before the
 * owner's actual Excel content is imported (PLAN.md §7/§11 open item 2).
 * Not a substitute for the real import — just enough to exercise and
 * demo the pipeline. Safe to re-run; skips a chapter/question it already
 * created via the same upsert/dedup paths the admin UI uses.
 *
 * Usage: npx tsx scripts/seed-sample-questions.ts
 */
import "./env";
import { eq } from "drizzle-orm";
import { db } from "../src/db";
import { exams, questions, type QuestionOption, type OptionKey } from "../src/db/schema";
import { upsertSyllabusNode } from "../src/db/syllabus";

type Sample = {
  chapter: string;
  stemNe: string;
  options: QuestionOption[];
  correctOptionKey: OptionKey;
};

const SAMPLES: Sample[] = [
  {
    chapter: "नेपालको संविधान",
    stemNe: "नेपालको संविधान कुन मितिमा जारी भएको हो ?",
    options: [
      { key: "a", textNe: "२०७२ असोज ३" },
      { key: "b", textNe: "२०७२ साउन १६" },
      { key: "c", textNe: "२०७३ वैशाख १" },
      { key: "d", textNe: "२०७१ चैत १५" },
    ],
    correctOptionKey: "a",
  },
  {
    chapter: "नेपालको संविधान",
    stemNe: "नेपालमा कति प्रदेश छन् ?",
    options: [
      { key: "a", textNe: "५" },
      { key: "b", textNe: "६" },
      { key: "c", textNe: "७" },
      { key: "d", textNe: "८" },
    ],
    correctOptionKey: "c",
  },
  {
    chapter: "नेपालको संविधान",
    stemNe: "नेपालको संविधानमा कति धारा छन् ?",
    options: [
      { key: "a", textNe: "३०८" },
      { key: "b", textNe: "३२५" },
      { key: "c", textNe: "३५१" },
      { key: "d", textNe: "३६५" },
    ],
    correctOptionKey: "c",
  },
  {
    chapter: "नेपालको भूगोल",
    stemNe: "नेपालको सबैभन्दा अग्लो हिमचुली कुन हो ?",
    options: [
      { key: "a", textNe: "कञ्चनजङ्घा" },
      { key: "b", textNe: "सगरमाथा" },
      { key: "c", textNe: "अन्नपूर्ण" },
      { key: "d", textNe: "धौलागिरी" },
    ],
    correctOptionKey: "b",
  },
  {
    chapter: "नेपालको भूगोल",
    stemNe: "नेपालको कुल क्षेत्रफल कति हो ?",
    options: [
      { key: "a", textNe: "१,४७,१८१ वर्ग कि.मि." },
      { key: "b", textNe: "१,५०,००० वर्ग कि.मि." },
      { key: "c", textNe: "१,४०,००० वर्ग कि.मि." },
      { key: "d", textNe: "१,५५,००० वर्ग कि.मि." },
    ],
    correctOptionKey: "a",
  },
];

async function main() {
  const [kharidar] = await db.select().from(exams).where(eq(exams.slug, "kharidar"));
  if (!kharidar) {
    console.error("No 'kharidar' exam found. Run `npm run db:seed` first.");
    process.exit(1);
  }

  let inserted = 0;
  for (const s of SAMPLES) {
    const node = await upsertSyllabusNode(kharidar.id, s.chapter);
    const [existing] = await db
      .select({ id: questions.id })
      .from(questions)
      .where(eq(questions.stemNe, s.stemNe));
    if (existing) continue;

    await db.insert(questions).values({
      syllabusNodeId: node.id,
      stemNe: s.stemNe,
      options: s.options,
      correctOptionKey: s.correctOptionKey,
      source: "curated",
      status: "published",
    });
    inserted++;
  }

  console.log(`Inserted ${inserted} new sample question(s) (${SAMPLES.length - inserted} already present).`);
  process.exit(0);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});

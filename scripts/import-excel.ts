/**
 * Imports past-paper questions from an Excel sheet (PLAN.md §7).
 *
 * Deliberately forgiving: with no `import.config.json` present, it only
 * inspects the file — prints every sheet name and its header row — and
 * stops. Nothing is written until a config maps real columns, because this
 * tool should never guess which column is "the answer".
 *
 * Usage:
 *   npm run import:excel -- --file path/to/questions.xlsx            # inspect
 *   npm run import:excel -- --file path/to/questions.xlsx --write    # import
 *
 * Idempotent: a question is skipped if an identical stem already exists
 * under the same syllabus node, so re-running after fixing a few rows in
 * the sheet never creates duplicates.
 */
import "./env";
import * as path from "node:path";
import * as fs from "node:fs";
import * as XLSX from "xlsx";
import { eq, and } from "drizzle-orm";
import { db } from "../src/db";
import { exams, syllabusNodes, questions } from "../src/db/schema";

type ImportConfig = {
  sheet: string | null;
  examSlug: string;
  columns: {
    chapter: string;
    stem: string;
    optionA: string;
    optionB: string;
    optionC: string;
    optionD: string;
    correct: string;
  };
  correctValueMap: Record<string, "a" | "b" | "c" | "d">;
};

const CONFIG_PATH = path.resolve(process.cwd(), "import.config.json");
const DEVANAGARI = /[ऀ-ॿ]/;

function slugify(input: string): string {
  return input
    .trim()
    .toLowerCase()
    .replace(/[^\p{L}\p{N}]+/gu, "-")
    .replace(/^-+|-+$/g, "");
}

/**
 * Heuristic for legacy Preeti-font Nepali: the cell is plausibly meant to be
 * Devanagari (it's the chapter/stem/option column) but contains only ASCII —
 * a strong sign it's Preeti-encoded glyphs rather than real Unicode. Preeti
 * text needs a dedicated converter; we don't guess the conversion here, we
 * just flag it loudly so it never silently becomes mojibake in the DB.
 */
function looksLikePreeti(value: string): boolean {
  const trimmed = value.trim();
  if (trimmed.length === 0) return false;
  if (DEVANAGARI.test(trimmed)) return false;
  // Plain English prose is also ASCII-only — only flag strings that are NOT
  // readable English (no vowels in normal distribution, or odd symbol runs
  // typical of Preeti, e.g. clusters of { } | ^ ).
  const hasPreetiSymbols = /[{}|^]/.test(trimmed);
  const looksEnglish = /^[A-Za-z0-9\s.,!?'"()%-]+$/.test(trimmed);
  return hasPreetiSymbols || !looksEnglish;
}

function readConfig(): ImportConfig {
  if (!fs.existsSync(CONFIG_PATH)) {
    console.log(
      `No import.config.json found at ${CONFIG_PATH}.\n` +
        `Copy import.config.example.json, point "columns" at your sheet's real\n` +
        `headers, then re-run. Running in inspect-only mode for now.\n`,
    );
    return null as unknown as ImportConfig;
  }
  return JSON.parse(fs.readFileSync(CONFIG_PATH, "utf-8"));
}

function inspect(workbook: XLSX.WorkBook) {
  console.log(`Sheets found: ${workbook.SheetNames.join(", ")}\n`);
  for (const name of workbook.SheetNames) {
    const sheet = workbook.Sheets[name];
    const rows = XLSX.utils.sheet_to_json<Record<string, unknown>>(sheet, {
      defval: "",
    });
    const headers = rows.length > 0 ? Object.keys(rows[0]) : [];
    console.log(`--- ${name} (${rows.length} rows) ---`);
    console.log(headers.length ? headers.join(" | ") : "(empty sheet)");
    if (rows.length > 0) {
      console.log("First row:", JSON.stringify(rows[0], null, 2));
    }
    console.log();
  }
}

async function run() {
  const fileArg = process.argv.indexOf("--file");
  const write = process.argv.includes("--write");
  if (fileArg === -1 || !process.argv[fileArg + 1]) {
    console.error("Usage: npm run import:excel -- --file <path> [--write]");
    process.exit(1);
  }
  const filePath = path.resolve(process.argv[fileArg + 1]);
  if (!fs.existsSync(filePath)) {
    console.error(`File not found: ${filePath}`);
    process.exit(1);
  }

  const workbook = XLSX.readFile(filePath);
  const config = readConfig();

  if (!config || !write) {
    inspect(workbook);
    if (!config) process.exit(0);
    console.log(
      "Config found but --write not passed. Dry run only — nothing written.",
    );
  }

  if (!config) process.exit(0);

  const sheetName = config.sheet ?? workbook.SheetNames[0];
  const sheet = workbook.Sheets[sheetName];
  if (!sheet) {
    console.error(`Sheet "${sheetName}" not found.`);
    process.exit(1);
  }
  const rows = XLSX.utils.sheet_to_json<Record<string, string>>(sheet, {
    defval: "",
  });

  const [exam] = await db
    .select()
    .from(exams)
    .where(eq(exams.slug, config.examSlug));
  if (!exam) {
    console.error(
      `Exam "${config.examSlug}" not found. Run "npm run db:seed" first.`,
    );
    process.exit(1);
  }

  const seenStems = new Set<string>();
  const preetiWarnings: number[] = [];
  const duplicateWarnings: number[] = [];
  const badOptionWarnings: number[] = [];
  let inserted = 0;
  let skippedExisting = 0;

  for (let i = 0; i < rows.length; i++) {
    const row = rows[i];
    const c = config.columns;
    const chapterRaw = String(row[c.chapter] ?? "").trim();
    const stem = String(row[c.stem] ?? "").trim();
    const options = [
      { key: "a" as const, text: String(row[c.optionA] ?? "").trim() },
      { key: "b" as const, text: String(row[c.optionB] ?? "").trim() },
      { key: "c" as const, text: String(row[c.optionC] ?? "").trim() },
      { key: "d" as const, text: String(row[c.optionD] ?? "").trim() },
    ];
    const correctRaw = String(row[c.correct] ?? "").trim();
    const correctKey = config.correctValueMap[correctRaw];

    if (!chapterRaw || !stem) continue; // blank/separator row

    for (const field of [chapterRaw, stem, ...options.map((o) => o.text)]) {
      if (looksLikePreeti(field)) {
        preetiWarnings.push(i + 2); // +2: 1-indexed + header row
        break;
      }
    }

    if (options.some((o) => !o.text) || !correctKey) {
      badOptionWarnings.push(i + 2);
      continue;
    }

    const stemKey = `${chapterRaw}::${stem}`;
    if (seenStems.has(stemKey)) {
      duplicateWarnings.push(i + 2);
      continue;
    }
    seenStems.add(stemKey);

    if (!write) continue;

    const chapterSlug = slugify(chapterRaw);
    let [node] = await db
      .select()
      .from(syllabusNodes)
      .where(
        and(
          eq(syllabusNodes.examId, exam.id),
          eq(syllabusNodes.slug, chapterSlug),
        ),
      );
    if (!node) {
      [node] = await db
        .insert(syllabusNodes)
        .values({
          examId: exam.id,
          slug: chapterSlug,
          titleNe: chapterRaw,
          titleEn: chapterRaw,
          depth: 0,
          path: `${exam.id}`,
        })
        .returning();
    }

    const [existing] = await db
      .select()
      .from(questions)
      .where(
        and(
          eq(questions.syllabusNodeId, node.id),
          eq(questions.stemNe, stem),
        ),
      );
    if (existing) {
      skippedExisting++;
      continue;
    }

    await db.insert(questions).values({
      syllabusNodeId: node.id,
      stemNe: stem,
      options: options.map((o) => ({ key: o.key, textNe: o.text })),
      correctOptionKey: correctKey,
      source: "past_paper",
      status: "draft",
      sourceRef: `${path.basename(filePath)}:${sheetName}:row${i + 2}`,
    });
    inserted++;
  }

  console.log(`\nRows read: ${rows.length}`);
  if (write) {
    console.log(`Inserted: ${inserted}`);
    console.log(`Skipped (already in DB): ${skippedExisting}`);
  }
  console.log(`Skipped (bad options / no correct answer): ${badOptionWarnings.length}`);
  if (badOptionWarnings.length) console.log(`  rows: ${badOptionWarnings.join(", ")}`);
  console.log(`Skipped (duplicate stem in sheet): ${duplicateWarnings.length}`);
  if (duplicateWarnings.length) console.log(`  rows: ${duplicateWarnings.join(", ")}`);
  console.log(`Suspected non-Unicode (Preeti) Nepali: ${preetiWarnings.length}`);
  if (preetiWarnings.length) {
    console.log(
      `  rows: ${preetiWarnings.join(", ")} — these need Preeti→Unicode conversion before import, or they will store as mojibake.`,
    );
  }

  process.exit(0);
}

run().catch((err) => {
  console.error(err);
  process.exit(1);
});

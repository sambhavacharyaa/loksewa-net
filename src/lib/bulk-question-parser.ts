import { looksLikePreeti } from "./preeti";
import type { OptionKey, QuestionOption } from "@/db/schema";

/**
 * Quick-entry format for the admin bulk-paste box (PLAN.md §9 Phase 2 —
 * "admin question CRUD + bulk paste"). The Excel importer (scripts/import-
 * excel.ts) remains the primary ingestion path for the owner's real past-
 * paper content; this is for adding a handful of questions by hand without
 * opening a spreadsheet.
 *
 * One block per question, separated by a blank line:
 *
 *   Q: <question text>
 *   A: <option a>
 *   B: <option b>
 *   C: <option c>
 *   D: <option d>
 *   ANSWER: B
 *
 * Deliberately forgiving in the same spirit as the Excel importer: a
 * malformed block is reported with its number and reason rather than
 * failing the whole paste.
 */

export type ParsedQuestion = {
  stemNe: string;
  options: QuestionOption[];
  correctOptionKey: OptionKey;
};

export type ParseError = { block: number; reason: string };

export type ParseResult = {
  questions: ParsedQuestion[];
  errors: ParseError[];
  preetiWarnings: number[]; // block numbers
};

const OPTION_KEYS: OptionKey[] = ["a", "b", "c", "d"];

export function parseBulkQuestions(input: string): ParseResult {
  const blocks = input
    .split(/\n\s*\n/)
    .map((b) => b.trim())
    .filter((b) => b.length > 0);

  const questions: ParsedQuestion[] = [];
  const errors: ParseError[] = [];
  const preetiWarnings: number[] = [];

  blocks.forEach((block, i) => {
    const blockNum = i + 1;
    const lines = block.split("\n").map((l) => l.trim());

    const qLine = lines.find((l) => /^Q:/i.test(l));
    const answerLine = lines.find((l) => /^ANSWER:/i.test(l));
    const optionLines: Record<OptionKey, string | undefined> = {
      a: lines.find((l) => /^A:/i.test(l))?.replace(/^A:/i, "").trim(),
      b: lines.find((l) => /^B:/i.test(l))?.replace(/^B:/i, "").trim(),
      c: lines.find((l) => /^C:/i.test(l))?.replace(/^C:/i, "").trim(),
      d: lines.find((l) => /^D:/i.test(l))?.replace(/^D:/i, "").trim(),
    };

    if (!qLine) {
      errors.push({ block: blockNum, reason: "Missing 'Q:' line" });
      return;
    }
    const stemNe = qLine.replace(/^Q:/i, "").trim();
    if (!stemNe) {
      errors.push({ block: blockNum, reason: "Question text is empty" });
      return;
    }

    const missingOptions = OPTION_KEYS.filter((k) => !optionLines[k]);
    if (missingOptions.length > 0) {
      errors.push({
        block: blockNum,
        reason: `Missing option(s): ${missingOptions.join(", ").toUpperCase()}`,
      });
      return;
    }

    if (!answerLine) {
      errors.push({ block: blockNum, reason: "Missing 'ANSWER:' line" });
      return;
    }
    const answerRaw = answerLine.replace(/^ANSWER:/i, "").trim().toLowerCase();
    if (!OPTION_KEYS.includes(answerRaw as OptionKey)) {
      errors.push({
        block: blockNum,
        reason: `ANSWER must be A, B, C or D (got "${answerRaw}")`,
      });
      return;
    }

    const fields = [stemNe, ...OPTION_KEYS.map((k) => optionLines[k]!)];
    if (fields.some(looksLikePreeti)) {
      preetiWarnings.push(blockNum);
    }

    questions.push({
      stemNe,
      options: OPTION_KEYS.map((k) => ({ key: k, textNe: optionLines[k]! })),
      correctOptionKey: answerRaw as OptionKey,
    });
  });

  return { questions, errors, preetiWarnings };
}

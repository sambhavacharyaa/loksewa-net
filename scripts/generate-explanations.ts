/**
 * Runs the Phase 3 AI explanation layer (PLAN.md §6a, §9 Phase 3).
 *
 * Two modes, matching the plan's own verify step — "dry-run a 10-question
 * batch and read the Nepali output before spending on 2,000":
 *
 *   npx tsx scripts/generate-explanations.ts --dry-run [--limit 10]
 *     Synchronous calls (client.messages.parse), prints every explanation
 *     for you to actually read, reports token/cache usage and an estimated
 *     cost. Writes nothing to the database.
 *
 *   npx tsx scripts/generate-explanations.ts --write [--limit N]
 *     Submits a real Message Batch (50% cheaper, async) for every
 *     published question missing explanations, polls until done, writes
 *     validated results into the `explanations` table. Idempotent —
 *     upserts on (questionId, locale, level), safe to re-run.
 *
 * Needs ANTHROPIC_API_KEY (PLAN.md §11 open item 6) — nothing else in this
 * repo can supply that.
 */
import "./env";
import Anthropic from "@anthropic-ai/sdk";
import { eq, notInArray, and } from "drizzle-orm";
import { db } from "../src/db";
import { questions, explanations } from "../src/db/schema";
import {
  anthropicClient,
  buildExplanationRequest,
  explanationRowsFromResponse,
  ExplanationResponseSchema,
  MODEL,
} from "../src/ai/explain";

// Opus 5.5 pricing (PLAN.md §6a, confirmed against the live skill reference
// at build time) — for the dry-run's cost estimate only; the real bill
// comes from the Anthropic Console, this is just so you know before you
// run --write.
const PRICE_PER_MTOK = {
  input: 4.0,
  output: 20.0,
  cacheWrite: 5.0, // ~1.25x input, standard 5-minute ephemeral TTL
  cacheRead: 0.2,
};
const BATCH_DISCOUNT = 0.5;

function estimateCost(usage: {
  input: number;
  output: number;
  cacheWrite: number;
  cacheRead: number;
}, batch: boolean) {
  const raw =
    (usage.input / 1e6) * PRICE_PER_MTOK.input +
    (usage.output / 1e6) * PRICE_PER_MTOK.output +
    (usage.cacheWrite / 1e6) * PRICE_PER_MTOK.cacheWrite +
    (usage.cacheRead / 1e6) * PRICE_PER_MTOK.cacheRead;
  return batch ? raw * BATCH_DISCOUNT : raw;
}

async function findQuestionsMissingExplanations(limit?: number) {
  // A question either has all 4 explanation rows or none — they're always
  // written together (explanationRowsFromResponse) — so the ne/standard
  // row alone is a reliable canary for "already done."
  const done = db
    .select({ id: explanations.questionId })
    .from(explanations)
    .where(and(eq(explanations.locale, "ne"), eq(explanations.level, "standard")));

  const query = db
    .select()
    .from(questions)
    .where(
      and(
        eq(questions.status, "published"),
        notInArray(questions.id, done),
      ),
    );

  return limit ? query.limit(limit) : query;
}

async function runDryRun(limit: number) {
  const client = anthropicClient();
  const targets = await findQuestionsMissingExplanations(limit);

  if (targets.length === 0) {
    console.log("Nothing to do — every published question already has explanations.");
    return;
  }

  console.log(`Dry run: ${targets.length} question(s). Nothing will be written to the DB.\n`);

  const usage = { input: 0, output: 0, cacheWrite: 0, cacheRead: 0 };
  let cacheReadSeenAfterFirst = false;

  for (let i = 0; i < targets.length; i++) {
    const q = targets[i];
    console.log(`${"=".repeat(60)}\n[${i + 1}/${targets.length}] ${q.stemNe}\n`);

    const response = await client.messages.parse(buildExplanationRequest(q));
    const u = response.usage;
    usage.input += u.input_tokens;
    usage.output += u.output_tokens;
    usage.cacheWrite += u.cache_creation_input_tokens ?? 0;
    usage.cacheRead += u.cache_read_input_tokens ?? 0;
    if (i > 0 && (u.cache_read_input_tokens ?? 0) > 0) cacheReadSeenAfterFirst = true;

    const parsed = response.parsed_output;
    if (!parsed) {
      console.log("  (structured output failed to parse — raw content below)");
      console.log(JSON.stringify(response.content, null, 2));
      continue;
    }

    console.log(`  ne: ${parsed.explanation_ne}`);
    console.log(`  en: ${parsed.explanation_en}`);
    console.log(`  simple (ne): ${parsed.simple_ne}`);
    console.log(`  simple (en): ${parsed.simple_en}`);
    for (const d of parsed.distractors) {
      if (d.option_key === q.correctOptionKey) continue;
      console.log(`  why ${d.option_key.toUpperCase()} is wrong: ${d.why_wrong_ne}`);
    }
    console.log(
      `  [usage: in=${u.input_tokens} out=${u.output_tokens} cache_write=${u.cache_creation_input_tokens ?? 0} cache_read=${u.cache_read_input_tokens ?? 0}]`,
    );
  }

  console.log(`\n${"=".repeat(60)}`);
  console.log(`Total usage: ${JSON.stringify(usage)}`);
  console.log(
    `Estimated cost (sync, no batch discount): $${estimateCost(usage, false).toFixed(4)}`,
  );
  if (targets.length > 1) {
    console.log(
      cacheReadSeenAfterFirst
        ? "✓ cache_read_input_tokens > 0 on a later call — prompt caching is working."
        : "⚠ cache_read_input_tokens was 0 on every call after the first — caching is NOT engaging. Check for a silent invalidator before relying on it in --write.",
    );
  }
}

async function runWrite(limit?: number) {
  const client = anthropicClient();
  const targets = await findQuestionsMissingExplanations(limit);

  if (targets.length === 0) {
    console.log("Nothing to do — every published question already has explanations.");
    return;
  }

  console.log(`Submitting a batch of ${targets.length} question(s)...`);
  const batch = await client.messages.batches.create({
    requests: targets.map((q) => ({
      custom_id: q.id,
      params: buildExplanationRequest(q),
    })),
  });
  console.log(`Batch ${batch.id} created, status: ${batch.processing_status}`);

  let current = batch;
  while (current.processing_status !== "ended") {
    await new Promise((r) => setTimeout(r, 30_000));
    current = await client.messages.batches.retrieve(batch.id);
    console.log(
      `  status: ${current.processing_status}, processing: ${current.request_counts.processing}, succeeded: ${current.request_counts.succeeded}, errored: ${current.request_counts.errored}`,
    );
  }

  console.log("Batch complete. Writing results...");

  const usage = { input: 0, output: 0, cacheWrite: 0, cacheRead: 0 };
  let written = 0;
  let failed = 0;

  for await (const result of await client.messages.batches.results(batch.id)) {
    const questionId = result.custom_id;

    if (result.result.type !== "succeeded") {
      console.warn(`  [${questionId}] ${result.result.type} — skipped`);
      failed++;
      continue;
    }

    const message = result.result.message;
    usage.input += message.usage.input_tokens;
    usage.output += message.usage.output_tokens;
    usage.cacheWrite += message.usage.cache_creation_input_tokens ?? 0;
    usage.cacheRead += message.usage.cache_read_input_tokens ?? 0;

    const textBlock = message.content.find(
      (b): b is Anthropic.TextBlock => b.type === "text",
    );
    if (!textBlock) {
      console.warn(`  [${questionId}] no text block in response — skipped`);
      failed++;
      continue;
    }

    const parsed = ExplanationResponseSchema.safeParse(JSON.parse(textBlock.text));
    if (!parsed.success) {
      console.warn(`  [${questionId}] schema validation failed: ${parsed.error.message}`);
      failed++;
      continue;
    }

    const rows = explanationRowsFromResponse(questionId, parsed.data);
    for (const row of rows) {
      await db
        .insert(explanations)
        .values(row)
        .onConflictDoUpdate({
          target: [explanations.questionId, explanations.locale, explanations.level],
          set: { body: row.body, distractorNotes: row.distractorNotes, model: row.model },
        });
    }
    written++;
  }

  console.log(`\nWritten: ${written} question(s) (${written * 4} explanation rows).`);
  console.log(`Failed/skipped: ${failed}`);
  console.log(`Total usage: ${JSON.stringify(usage)}`);
  console.log(`Estimated cost (batch, 50% discount): $${estimateCost(usage, true).toFixed(4)}`);
}

async function main() {
  const dryRun = process.argv.includes("--dry-run");
  const write = process.argv.includes("--write");
  const limitArg = process.argv.indexOf("--limit");
  const limit = limitArg !== -1 ? Number(process.argv[limitArg + 1]) : undefined;

  if (!dryRun && !write) {
    console.error("Usage: npx tsx scripts/generate-explanations.ts --dry-run|--write [--limit N]");
    process.exit(1);
  }
  if (dryRun && write) {
    console.error("Pass --dry-run or --write, not both.");
    process.exit(1);
  }

  console.log(`Model: ${MODEL}\n`);

  if (dryRun) {
    await runDryRun(limit ?? 10);
  } else {
    await runWrite(limit);
  }

  process.exit(0);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});

import {
  pgTable,
  text,
  timestamp,
  integer,
  boolean,
  jsonb,
  uuid,
  primaryKey,
  pgEnum,
  uniqueIndex,
  index,
} from "drizzle-orm/pg-core";
import { relations } from "drizzle-orm";
import type { AdapterAccountType } from "next-auth/adapters";

export type OptionKey = "a" | "b" | "c" | "d";

export type QuestionOption = {
  key: OptionKey;
  textNe: string;
  textEn?: string;
};

// ---------------------------------------------------------------------------
// Enums
// ---------------------------------------------------------------------------

export const localeEnum = pgEnum("locale", ["ne", "en"]);
export const explanationLevelEnum = pgEnum("explanation_level", [
  "standard",
  "simple",
]);
export const questionSourceEnum = pgEnum("question_source", [
  "past_paper",
  "curated",
  "crowd",
]);
export const questionStatusEnum = pgEnum("question_status", [
  "draft",
  "published",
  "retired",
]);
export const planEnum = pgEnum("plan", ["free", "pro"]);
export const noticeStatusEnum = pgEnum("notice_status", [
  "pending_review",
  "published",
  "rejected",
]);
export const reviewKindEnum = pgEnum("review_kind", [
  "notice",
  "explanation_report",
  "question_submission",
  "content_report", // a reported post or comment (PLAN.md §9 Phase 4)
]);
export const reviewStatusEnum = pgEnum("review_status", [
  "pending",
  "approved",
  "rejected",
]);

// ---------------------------------------------------------------------------
// Auth.js tables (Drizzle adapter shape)
// ---------------------------------------------------------------------------

export const users = pgTable("users", {
  id: uuid("id").primaryKey().defaultRandom(),
  name: text("name"),
  email: text("email").unique().notNull(),
  emailVerified: timestamp("email_verified", { mode: "date" }),
  image: text("image"),
  preferredLocale: localeEnum("preferred_locale").default("ne").notNull(),
  // Hand-set directly in the DB for now — no self-service admin signup.
  isAdmin: boolean("is_admin").default(false).notNull(),
  createdAt: timestamp("created_at").defaultNow().notNull(),
});

export const accounts = pgTable(
  "accounts",
  {
    userId: uuid("user_id")
      .notNull()
      .references(() => users.id, { onDelete: "cascade" }),
    type: text("type").$type<AdapterAccountType>().notNull(),
    provider: text("provider").notNull(),
    providerAccountId: text("provider_account_id").notNull(),
    refresh_token: text("refresh_token"),
    access_token: text("access_token"),
    expires_at: integer("expires_at"),
    token_type: text("token_type"),
    scope: text("scope"),
    id_token: text("id_token"),
    session_state: text("session_state"),
  },
  (account) => [
    primaryKey({
      columns: [account.provider, account.providerAccountId],
    }),
  ],
);

export const sessions = pgTable("sessions", {
  sessionToken: text("session_token").primaryKey(),
  userId: uuid("user_id")
    .notNull()
    .references(() => users.id, { onDelete: "cascade" }),
  expires: timestamp("expires", { mode: "date" }).notNull(),
});

export const verificationTokens = pgTable(
  "verification_tokens",
  {
    identifier: text("identifier").notNull(),
    token: text("token").notNull(),
    expires: timestamp("expires", { mode: "date" }).notNull(),
  },
  (vt) => [primaryKey({ columns: [vt.identifier, vt.token] })],
);

// ---------------------------------------------------------------------------
// Entitlements — exists from day one even though everything is free at
// launch (PLAN.md §2 decision 6). No migration needed when paid tiers ship.
// ---------------------------------------------------------------------------

export const entitlements = pgTable("entitlements", {
  id: uuid("id").primaryKey().defaultRandom(),
  userId: uuid("user_id")
    .notNull()
    .references(() => users.id, { onDelete: "cascade" })
    .unique(),
  plan: planEnum("plan").default("free").notNull(),
  access: text("access").array().default([]).notNull(),
  expiresAt: timestamp("expires_at"),
  createdAt: timestamp("created_at").defaultNow().notNull(),
});

// ---------------------------------------------------------------------------
// Exam content tree: exams -> syllabus_nodes (tree) -> questions
// ---------------------------------------------------------------------------

export const exams = pgTable("exams", {
  id: uuid("id").primaryKey().defaultRandom(),
  slug: text("slug").unique().notNull(), // e.g. "kharidar"
  titleNe: text("title_ne").notNull(),
  titleEn: text("title_en").notNull(),
  descriptionNe: text("description_ne"),
  descriptionEn: text("description_en"),
  createdAt: timestamp("created_at").defaultNow().notNull(),
});

export const syllabusNodes = pgTable(
  "syllabus_nodes",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    examId: uuid("exam_id")
      .notNull()
      .references(() => exams.id, { onDelete: "cascade" }),
    parentId: uuid("parent_id"),
    slug: text("slug").notNull(),
    titleNe: text("title_ne").notNull(),
    titleEn: text("title_en").notNull(),
    depth: integer("depth").default(0).notNull(),
    // Materialized path of ancestor ids, e.g. "examId.parentId.id" — avoids
    // a recursive CTE for "give me the breadcrumb" and "all descendants".
    path: text("path").notNull(),
    sortOrder: integer("sort_order").default(0).notNull(),
  },
  (t) => [
    uniqueIndex("syllabus_nodes_exam_slug_idx").on(t.examId, t.slug),
    index("syllabus_nodes_path_idx").on(t.path),
  ],
);

export const questions = pgTable(
  "questions",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    syllabusNodeId: uuid("syllabus_node_id")
      .notNull()
      .references(() => syllabusNodes.id, { onDelete: "restrict" }),
    stemNe: text("stem_ne").notNull(),
    stemEn: text("stem_en"),
    options: jsonb("options").$type<QuestionOption[]>().notNull(),
    correctOptionKey: text("correct_option_key").$type<OptionKey>().notNull(),
    source: questionSourceEnum("source").default("curated").notNull(),
    status: questionStatusEnum("status").default("draft").notNull(),
    examYear: integer("exam_year"),
    sourceRef: text("source_ref"), // e.g. original Excel row / past-paper ref
    verifiedBy: uuid("verified_by").references(() => users.id),
    createdAt: timestamp("created_at").defaultNow().notNull(),
    updatedAt: timestamp("updated_at").defaultNow().notNull(),
  },
  (t) => [index("questions_syllabus_node_idx").on(t.syllabusNodeId)],
);

// Every explanation a student will ever read is pre-generated — never
// produced on the request path (PLAN.md §6). locale x level = 4 rows/question.
export const explanations = pgTable(
  "explanations",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    questionId: uuid("question_id")
      .notNull()
      .references(() => questions.id, { onDelete: "cascade" }),
    locale: localeEnum("locale").notNull(),
    level: explanationLevelEnum("level").notNull(),
    body: text("body").notNull(),
    distractorNotes: jsonb("distractor_notes"), // [{ optionKey, whyWrong }]
    model: text("model"), // e.g. "claude-opus-5-5"
    reviewedBy: uuid("reviewed_by").references(() => users.id),
    createdAt: timestamp("created_at").defaultNow().notNull(),
  },
  (t) => [
    uniqueIndex("explanations_question_locale_level_idx").on(
      t.questionId,
      t.locale,
      t.level,
    ),
  ],
);

// ---------------------------------------------------------------------------
// Mock tests
// ---------------------------------------------------------------------------

export const mockTests = pgTable("mock_tests", {
  id: uuid("id").primaryKey().defaultRandom(),
  examId: uuid("exam_id")
    .notNull()
    .references(() => exams.id, { onDelete: "cascade" }),
  titleNe: text("title_ne").notNull(),
  titleEn: text("title_en").notNull(),
  durationMinutes: integer("duration_minutes").notNull(),
  createdAt: timestamp("created_at").defaultNow().notNull(),
});

export const mockTestQuestions = pgTable(
  "mock_test_questions",
  {
    mockTestId: uuid("mock_test_id")
      .notNull()
      .references(() => mockTests.id, { onDelete: "cascade" }),
    questionId: uuid("question_id")
      .notNull()
      .references(() => questions.id, { onDelete: "cascade" }),
    sortOrder: integer("sort_order").default(0).notNull(),
  },
  (t) => [primaryKey({ columns: [t.mockTestId, t.questionId] })],
);

// ---------------------------------------------------------------------------
// Attempts & mastery tracking
// ---------------------------------------------------------------------------

export const attempts = pgTable("attempts", {
  id: uuid("id").primaryKey().defaultRandom(),
  userId: uuid("user_id")
    .notNull()
    .references(() => users.id, { onDelete: "cascade" }),
  mockTestId: uuid("mock_test_id").references(() => mockTests.id),
  syllabusNodeId: uuid("syllabus_node_id").references(() => syllabusNodes.id),
  startedAt: timestamp("started_at").defaultNow().notNull(),
  finishedAt: timestamp("finished_at"),
  score: integer("score"),
  totalQuestions: integer("total_questions"),
});

export const attemptAnswers = pgTable(
  "attempt_answers",
  {
    attemptId: uuid("attempt_id")
      .notNull()
      .references(() => attempts.id, { onDelete: "cascade" }),
    questionId: uuid("question_id")
      .notNull()
      .references(() => questions.id, { onDelete: "cascade" }),
    chosenOptionKey: text("chosen_option_key"),
    isCorrect: boolean("is_correct").notNull(),
    answeredAt: timestamp("answered_at").defaultNow().notNull(),
  },
  (t) => [primaryKey({ columns: [t.attemptId, t.questionId] })],
);

export const topicMastery = pgTable(
  "topic_mastery",
  {
    userId: uuid("user_id")
      .notNull()
      .references(() => users.id, { onDelete: "cascade" }),
    syllabusNodeId: uuid("syllabus_node_id")
      .notNull()
      .references(() => syllabusNodes.id, { onDelete: "cascade" }),
    correct: integer("correct").default(0).notNull(),
    total: integer("total").default(0).notNull(),
    lastSeenAt: timestamp("last_seen_at").defaultNow().notNull(),
  },
  (t) => [primaryKey({ columns: [t.userId, t.syllabusNodeId] })],
);

// ---------------------------------------------------------------------------
// Community: posts, comments, votes, contribution points
// ---------------------------------------------------------------------------

// visible/hidden rather than hard delete — a moderated post or comment
// stays for audit (who posted what, what was reported) instead of
// vanishing, matching the status-enum pattern questions/notices already use.
export const contentStatusEnum = pgEnum("content_status", ["visible", "hidden"]);

export const posts = pgTable(
  "posts",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    authorId: uuid("author_id")
      .notNull()
      .references(() => users.id, { onDelete: "cascade" }),
    examId: uuid("exam_id").references(() => exams.id),
    slug: text("slug").unique().notNull(),
    title: text("title").notNull(),
    body: text("body").notNull(),
    locale: localeEnum("locale").default("ne").notNull(),
    status: contentStatusEnum("status").default("visible").notNull(),
    createdAt: timestamp("created_at").defaultNow().notNull(),
    updatedAt: timestamp("updated_at").defaultNow().notNull(),
  },
  (t) => [index("posts_exam_created_idx").on(t.examId, t.createdAt)],
);

export const comments = pgTable(
  "comments",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    postId: uuid("post_id")
      .notNull()
      .references(() => posts.id, { onDelete: "cascade" }),
    authorId: uuid("author_id")
      .notNull()
      .references(() => users.id, { onDelete: "cascade" }),
    parentCommentId: uuid("parent_comment_id"),
    body: text("body").notNull(),
    status: contentStatusEnum("status").default("visible").notNull(),
    createdAt: timestamp("created_at").defaultNow().notNull(),
  },
  (t) => [index("comments_post_idx").on(t.postId)],
);

// Two tables, not one with nullable postId/commentId — a composite PRIMARY
// KEY forces every column in it to NOT NULL in Postgres regardless of how
// the column itself is declared, which would have made "vote on a post, OR
// a comment, never both" impossible to actually insert. Caught by checking
// `\d votes` against a real migrated DB before anything was built on it.
// value is 1, -1 or 0 (no active vote) — a toggle-off UPDATEs to 0 rather
// than deleting the row. The row has to survive toggle-off so `awarded`
// can survive it too: without that, repeatedly toggling a vote off and
// back on would re-insert a fresh row each time and re-award the point
// every time, which is exactly the point-farming bug this was built to
// close (found by actually testing the toggle sequence, not by
// inspection — see PLAN.md Phase 4 notes).
export const postVotes = pgTable(
  "post_votes",
  {
    userId: uuid("user_id")
      .notNull()
      .references(() => users.id, { onDelete: "cascade" }),
    postId: uuid("post_id")
      .notNull()
      .references(() => posts.id, { onDelete: "cascade" }),
    value: integer("value").notNull(),
    awarded: boolean("awarded").default(false).notNull(),
  },
  (t) => [primaryKey({ columns: [t.userId, t.postId] })],
);

export const commentVotes = pgTable(
  "comment_votes",
  {
    userId: uuid("user_id")
      .notNull()
      .references(() => users.id, { onDelete: "cascade" }),
    commentId: uuid("comment_id")
      .notNull()
      .references(() => comments.id, { onDelete: "cascade" }),
    value: integer("value").notNull(),
    awarded: boolean("awarded").default(false).notNull(),
  },
  (t) => [primaryKey({ columns: [t.userId, t.commentId] })],
);

export const contributions = pgTable("contributions", {
  id: uuid("id").primaryKey().defaultRandom(),
  userId: uuid("user_id")
    .notNull()
    .references(() => users.id, { onDelete: "cascade" }),
  points: integer("points").notNull(),
  kind: text("kind").notNull(), // e.g. "post_upvoted", "question_submitted"
  refId: uuid("ref_id"),
  createdAt: timestamp("created_at").defaultNow().notNull(),
});

// ---------------------------------------------------------------------------
// PSC notices — scraped, never auto-published (PLAN.md §2 decision 7)
// ---------------------------------------------------------------------------

export const notices = pgTable(
  "notices",
  {
    id: uuid("id").primaryKey().defaultRandom(),
    // The source site's own notice id (from the scraped API) — the real
    // dedupe key. sourceUrl can be a PDF link and isn't always stable;
    // sourceId is what the diff in the scraper job actually checks.
    sourceId: text("source_id").unique().notNull(),
    sourceUrl: text("source_url").notNull(),
    titleNe: text("title_ne").notNull(),
    titleEn: text("title_en"),
    slug: text("slug").unique().notNull(),
    // Raw scraped text, kept for the admin review UI and as the input to
    // the Ollama summarise job — never shown to the public directly.
    bodyNe: text("body_ne"),
    publishedAt: timestamp("published_at"),
    examTags: text("exam_tags").array().default([]).notNull(),
    pdfUrl: text("pdf_url"),
    summaryNe: text("summary_ne"),
    summaryEn: text("summary_en"),
    status: noticeStatusEnum("status").default("pending_review").notNull(),
    createdAt: timestamp("created_at").defaultNow().notNull(),
    updatedAt: timestamp("updated_at").defaultNow().notNull(),
  },
  (t) => [index("notices_status_published_idx").on(t.status, t.publishedAt)],
);

// Web push subscriptions (PLAN.md §9 Phase 1). userId is nullable — a
// visitor can subscribe to notice alerts before ever signing in.
export const pushSubscriptions = pgTable("push_subscriptions", {
  id: uuid("id").primaryKey().defaultRandom(),
  userId: uuid("user_id").references(() => users.id, { onDelete: "cascade" }),
  endpoint: text("endpoint").unique().notNull(),
  p256dh: text("p256dh").notNull(),
  auth: text("auth").notNull(),
  locale: localeEnum("locale").default("ne").notNull(),
  createdAt: timestamp("created_at").defaultNow().notNull(),
});

// One moderation surface for scraped notices, reported explanations and
// crowd-submitted questions (PLAN.md §5 note).
export const reviewQueue = pgTable("review_queue", {
  id: uuid("id").primaryKey().defaultRandom(),
  kind: reviewKindEnum("kind").notNull(),
  payload: jsonb("payload").notNull(),
  status: reviewStatusEnum("status").default("pending").notNull(),
  reviewedBy: uuid("reviewed_by").references(() => users.id),
  createdAt: timestamp("created_at").defaultNow().notNull(),
  reviewedAt: timestamp("reviewed_at"),
});

// ---------------------------------------------------------------------------
// Relations
// ---------------------------------------------------------------------------

export const usersRelations = relations(users, ({ many, one }) => ({
  accounts: many(accounts),
  sessions: many(sessions),
  entitlement: one(entitlements, {
    fields: [users.id],
    references: [entitlements.userId],
  }),
  attempts: many(attempts),
  posts: many(posts),
}));

export const examsRelations = relations(exams, ({ many }) => ({
  syllabusNodes: many(syllabusNodes),
  mockTests: many(mockTests),
}));

export const syllabusNodesRelations = relations(
  syllabusNodes,
  ({ one, many }) => ({
    exam: one(exams, {
      fields: [syllabusNodes.examId],
      references: [exams.id],
    }),
    questions: many(questions),
  }),
);

export const questionsRelations = relations(questions, ({ one, many }) => ({
  syllabusNode: one(syllabusNodes, {
    fields: [questions.syllabusNodeId],
    references: [syllabusNodes.id],
  }),
  explanations: many(explanations),
}));

export const explanationsRelations = relations(explanations, ({ one }) => ({
  question: one(questions, {
    fields: [explanations.questionId],
    references: [questions.id],
  }),
}));

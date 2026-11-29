import { randomBytes } from "node:crypto";
import { and, desc, eq, gte, sql } from "drizzle-orm";
import { db } from "./index";
import {
  posts,
  comments,
  postVotes,
  commentVotes,
  contributions,
  reviewQueue,
  users,
} from "./schema";
import { slugify } from "../lib/slugify";
import type { Locale } from "@/i18n/routing";

// Deliberately simple point values (PLAN.md §9 Phase 4) — no configurable
// policy table, just constants. Points are awarded only on a brand-new
// upvote and never clawed back on a later downvote/un-vote — a documented
// v1 simplification (PLAN.md Phase 4 notes), not an oversight.
const POINTS = {
  postCreated: 2,
  commentCreated: 1,
  postUpvoted: 1,
  commentUpvoted: 1,
} as const;

async function awardPoints(userId: string, points: number, kind: string, refId: string) {
  await db.insert(contributions).values({ userId, points, kind, refId });
}

export async function createPost(input: {
  authorId: string;
  examId: string | null;
  title: string;
  body: string;
  locale: Locale;
}) {
  const slug = `${slugify(input.title).slice(0, 50)}-${randomBytes(4).toString("hex")}`;

  const [post] = await db
    .insert(posts)
    .values({
      authorId: input.authorId,
      examId: input.examId,
      slug,
      title: input.title,
      body: input.body,
      locale: input.locale,
    })
    .returning();

  await awardPoints(input.authorId, POINTS.postCreated, "post_created", post.id);
  return post;
}

export async function createComment(input: {
  postId: string;
  authorId: string;
  parentCommentId: string | null;
  body: string;
}) {
  const [comment] = await db
    .insert(comments)
    .values({
      postId: input.postId,
      authorId: input.authorId,
      parentCommentId: input.parentCommentId,
      body: input.body,
    })
    .returning();

  await awardPoints(input.authorId, POINTS.commentCreated, "comment_created", comment.id);
  return comment;
}

/**
 * Toggle-vote on a post: same value again removes the vote, a different
 * value switches it, no existing vote inserts one. Returns the resulting
 * net score so the caller can update the UI without a second query.
 */
export async function voteOnPost(userId: string, postId: string, value: 1 | -1) {
  const [post] = await db.select().from(posts).where(eq(posts.id, postId));
  if (!post) throw new Error("Post not found");

  const [existing] = await db
    .select()
    .from(postVotes)
    .where(and(eq(postVotes.userId, userId), eq(postVotes.postId, postId)));

  // Toggling off sets value to 0 rather than deleting the row — `awarded`
  // has to survive a toggle cycle, or re-toggling on would re-award the
  // point every time (the exact bug a real test of this sequence caught).
  const nextValue = existing?.value === value ? 0 : value;
  const shouldAward = nextValue === 1 && !existing?.awarded && post.authorId !== userId;

  await db
    .insert(postVotes)
    .values({ userId, postId, value: nextValue, awarded: shouldAward || !!existing?.awarded })
    .onConflictDoUpdate({
      target: [postVotes.userId, postVotes.postId],
      set: { value: nextValue, awarded: shouldAward ? true : sql`${postVotes.awarded}` },
    });

  if (shouldAward) {
    await awardPoints(post.authorId, POINTS.postUpvoted, "post_upvoted", postId);
  }

  const [{ score }] = await db
    .select({ score: sql<number>`coalesce(sum(${postVotes.value}), 0)` })
    .from(postVotes)
    .where(eq(postVotes.postId, postId));
  return score;
}

export async function voteOnComment(userId: string, commentId: string, value: 1 | -1) {
  const [comment] = await db.select().from(comments).where(eq(comments.id, commentId));
  if (!comment) throw new Error("Comment not found");

  const [existing] = await db
    .select()
    .from(commentVotes)
    .where(and(eq(commentVotes.userId, userId), eq(commentVotes.commentId, commentId)));

  const nextValue = existing?.value === value ? 0 : value;
  const shouldAward = nextValue === 1 && !existing?.awarded && comment.authorId !== userId;

  await db
    .insert(commentVotes)
    .values({ userId, commentId, value: nextValue, awarded: shouldAward || !!existing?.awarded })
    .onConflictDoUpdate({
      target: [commentVotes.userId, commentVotes.commentId],
      set: { value: nextValue, awarded: shouldAward ? true : sql`${commentVotes.awarded}` },
    });

  if (shouldAward) {
    await awardPoints(comment.authorId, POINTS.commentUpvoted, "comment_upvoted", commentId);
  }

  const [{ score }] = await db
    .select({ score: sql<number>`coalesce(sum(${commentVotes.value}), 0)` })
    .from(commentVotes)
    .where(eq(commentVotes.commentId, commentId));
  return score;
}

/** One moderation surface for scraped notices, reported explanations, and
 * now reported community content (PLAN.md §5 note). */
export async function reportContent(input: {
  userId: string;
  contentType: "post" | "comment";
  contentId: string;
  note?: string;
}) {
  await db.insert(reviewQueue).values({
    kind: "content_report",
    payload: {
      contentType: input.contentType,
      contentId: input.contentId,
      reportedBy: input.userId,
      note: input.note ?? null,
    },
    status: "pending",
  });
}

export type LeaderboardPeriod = "week" | "month" | "all";

/**
 * Top contributors by summed points over a window. "week"/"month" are
 * rolling windows (last 7/30 days), not calendar-aligned — simplest
 * correct interpretation, matches the reference site's own tabs.
 */
export async function getLeaderboard(period: LeaderboardPeriod, limit = 20) {
  const since =
    period === "week"
      ? sql`now() - interval '7 days'`
      : period === "month"
        ? sql`now() - interval '30 days'`
        : null;

  return db
    .select({
      userId: contributions.userId,
      name: users.name,
      email: users.email,
      points: sql<number>`sum(${contributions.points})`,
    })
    .from(contributions)
    .innerJoin(users, eq(contributions.userId, users.id))
    .where(since ? gte(contributions.createdAt, since) : undefined)
    .groupBy(contributions.userId, users.name, users.email)
    .orderBy(desc(sql`sum(${contributions.points})`))
    .limit(limit);
}

export async function getUserTotalPoints(userId: string): Promise<number> {
  const [row] = await db
    .select({ points: sql<number>`coalesce(sum(${contributions.points}), 0)` })
    .from(contributions)
    .where(eq(contributions.userId, userId));
  return row?.points ?? 0;
}

export async function listPosts(limit = 20) {
  return db
    .select({
      id: posts.id,
      slug: posts.slug,
      title: posts.title,
      authorName: users.name,
      examId: posts.examId,
      createdAt: posts.createdAt,
      score: sql<number>`coalesce((select sum(${postVotes.value}) from ${postVotes} where ${postVotes.postId} = ${posts.id}), 0)`,
      commentCount: sql<number>`(select count(*) from ${comments} where ${comments.postId} = ${posts.id})`,
    })
    .from(posts)
    .innerJoin(users, eq(posts.authorId, users.id))
    .where(eq(posts.status, "visible"))
    .orderBy(desc(posts.createdAt))
    .limit(limit);
}

export async function getPostBySlug(slug: string) {
  const [row] = await db
    .select({
      id: posts.id,
      slug: posts.slug,
      title: posts.title,
      body: posts.body,
      authorName: users.name,
      examId: posts.examId,
      createdAt: posts.createdAt,
      score: sql<number>`coalesce((select sum(${postVotes.value}) from ${postVotes} where ${postVotes.postId} = ${posts.id}), 0)`,
    })
    .from(posts)
    .innerJoin(users, eq(posts.authorId, users.id))
    .where(and(eq(posts.slug, slug), eq(posts.status, "visible")));
  return row ?? null;
}

export type PostComment = {
  id: string;
  body: string;
  authorName: string | null;
  parentCommentId: string | null;
  createdAt: Date;
  score: number;
};

export async function getCommentsForPost(postId: string): Promise<PostComment[]> {
  return db
    .select({
      id: comments.id,
      body: comments.body,
      authorName: users.name,
      parentCommentId: comments.parentCommentId,
      createdAt: comments.createdAt,
      score: sql<number>`coalesce((select sum(${commentVotes.value}) from ${commentVotes} where ${commentVotes.commentId} = ${comments.id}), 0)`,
    })
    .from(comments)
    .innerJoin(users, eq(comments.authorId, users.id))
    .where(and(eq(comments.postId, postId), eq(comments.status, "visible")))
    .orderBy(comments.createdAt);
}

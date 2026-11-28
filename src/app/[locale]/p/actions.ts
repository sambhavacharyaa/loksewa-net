"use server";

import { revalidatePath } from "next/cache";
import { auth } from "@/auth";
import {
  createPost,
  createComment,
  voteOnPost,
  voteOnComment,
  reportContent,
} from "@/db/community";
import type { Locale } from "@/i18n/routing";

async function requireUserId() {
  const session = await auth();
  if (!session?.user?.id) throw new Error("Not signed in");
  return session.user.id;
}

export async function createPostAction(input: {
  examId: string | null;
  title: string;
  body: string;
  locale: Locale;
}) {
  const userId = await requireUserId();
  const post = await createPost({ ...input, authorId: userId });
  return post;
}

export async function createCommentAction(input: {
  postId: string;
  parentCommentId: string | null;
  body: string;
}) {
  const userId = await requireUserId();
  await createComment({ ...input, authorId: userId });
  revalidatePath("/[locale]/p/[slug]", "page");
}

export async function votePost(postId: string, value: 1 | -1) {
  const userId = await requireUserId();
  return voteOnPost(userId, postId, value);
}

export async function voteComment(commentId: string, value: 1 | -1) {
  const userId = await requireUserId();
  return voteOnComment(userId, commentId, value);
}

export async function reportPostOrComment(
  contentType: "post" | "comment",
  contentId: string,
  note?: string,
) {
  const userId = await requireUserId();
  await reportContent({ userId, contentType, contentId, note });
}

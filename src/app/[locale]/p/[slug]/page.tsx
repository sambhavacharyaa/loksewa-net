import { notFound } from "next/navigation";
import { getTranslations } from "next-intl/server";
import { auth } from "@/auth";
import { getPostBySlug, getCommentsForPost, type PostComment } from "@/db/community";
import { decodeSlug } from "@/lib/decode-slug";
import { Link } from "@/i18n/navigation";
import { VoteButtons } from "@/components/community/vote-buttons";
import { ReportButton } from "@/components/community/report-button";
import { CommentForm } from "@/components/community/comment-form";
import { ReplyToggle } from "@/components/community/reply-toggle";
import type { Locale } from "@/i18n/routing";

// Comments and vote scores are read fresh on every visit, and a new
// comment calls router.refresh() rather than relying on cache — this page
// must always reflect the latest state.
export const dynamic = "force-dynamic";

function CommentItem({
  comment,
  replies,
  postId,
  canComment,
}: {
  comment: PostComment;
  replies: PostComment[];
  postId: string;
  canComment: boolean;
}) {
  return (
    <div className="rounded-md border border-border bg-surface p-3">
      <p className="text-sm" lang="ne">
        {comment.body}
      </p>
      <div className="mt-2 flex items-center gap-3">
        <VoteButtons type="comment" id={comment.id} initialScore={comment.score} />
        <span className="text-xs text-muted">{comment.authorName}</span>
        {canComment && <ReplyToggle postId={postId} parentCommentId={comment.id} />}
        <ReportButton contentType="comment" contentId={comment.id} />
      </div>

      {replies.length > 0 && (
        <div className="mt-3 flex flex-col gap-2 border-l border-border pl-3">
          {replies.map((reply) => (
            <div key={reply.id}>
              <p className="text-sm" lang="ne">
                {reply.body}
              </p>
              <div className="mt-1 flex items-center gap-3">
                <VoteButtons type="comment" id={reply.id} initialScore={reply.score} />
                <span className="text-xs text-muted">{reply.authorName}</span>
                <ReportButton contentType="comment" contentId={reply.id} />
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default async function PostPage({
  params,
}: {
  params: Promise<{ locale: Locale; slug: string }>;
}) {
  const { slug: rawSlug } = await params;
  const slug = decodeSlug(rawSlug);
  const t = await getTranslations("community");
  const session = await auth();

  const post = await getPostBySlug(slug);
  if (!post) notFound();

  const allComments = await getCommentsForPost(post.id);
  const topLevel = allComments.filter((c) => !c.parentCommentId);
  const repliesByParent = new Map<string, PostComment[]>();
  for (const c of allComments) {
    if (c.parentCommentId) {
      const list = repliesByParent.get(c.parentCommentId) ?? [];
      list.push(c);
      repliesByParent.set(c.parentCommentId, list);
    }
  }

  return (
    <article className="flex flex-col gap-4">
      <div className="flex items-start gap-3">
        <VoteButtons type="post" id={post.id} initialScore={post.score} />
        <div className="min-w-0">
          <h1 className="text-lg font-semibold" lang="ne">
            {post.title}
          </h1>
          <p className="text-xs text-muted">
            {post.authorName} · {post.createdAt.toISOString().slice(0, 10)}
          </p>
        </div>
      </div>

      <p className="whitespace-pre-wrap text-sm" lang="ne">
        {post.body}
      </p>

      <ReportButton contentType="post" contentId={post.id} />

      <section className="mt-2 flex flex-col gap-3 border-t border-border pt-4">
        <h2 className="text-sm font-semibold">
          {t("comments")} ({allComments.length})
        </h2>

        {session?.user ? (
          <CommentForm postId={post.id} />
        ) : (
          <Link href="/auth/sign-in" className="text-sm text-primary">
            {t("signInToComment")}
          </Link>
        )}

        <div className="flex flex-col gap-3">
          {topLevel.map((comment) => (
            <CommentItem
              key={comment.id}
              comment={comment}
              replies={repliesByParent.get(comment.id) ?? []}
              postId={post.id}
              canComment={!!session?.user}
            />
          ))}
        </div>
      </section>

      <Link href="/" className="mt-2 text-sm text-primary">
        ← {t("backToCommunity")}
      </Link>
    </article>
  );
}

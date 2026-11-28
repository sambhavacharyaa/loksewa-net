ALTER TABLE "comment_votes" ADD COLUMN "awarded" boolean DEFAULT false NOT NULL;--> statement-breakpoint
ALTER TABLE "post_votes" ADD COLUMN "awarded" boolean DEFAULT false NOT NULL;
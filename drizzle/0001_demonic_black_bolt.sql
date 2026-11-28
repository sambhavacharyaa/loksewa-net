CREATE TABLE "push_subscriptions" (
	"id" uuid PRIMARY KEY DEFAULT gen_random_uuid() NOT NULL,
	"user_id" uuid,
	"endpoint" text NOT NULL,
	"p256dh" text NOT NULL,
	"auth" text NOT NULL,
	"locale" "locale" DEFAULT 'ne' NOT NULL,
	"created_at" timestamp DEFAULT now() NOT NULL,
	CONSTRAINT "push_subscriptions_endpoint_unique" UNIQUE("endpoint")
);
--> statement-breakpoint
ALTER TABLE "notices" DROP CONSTRAINT "notices_source_url_unique";--> statement-breakpoint
ALTER TABLE "notices" ADD COLUMN "source_id" text NOT NULL;--> statement-breakpoint
ALTER TABLE "notices" ADD COLUMN "title_ne" text NOT NULL;--> statement-breakpoint
ALTER TABLE "notices" ADD COLUMN "title_en" text;--> statement-breakpoint
ALTER TABLE "notices" ADD COLUMN "slug" text NOT NULL;--> statement-breakpoint
ALTER TABLE "notices" ADD COLUMN "body_ne" text;--> statement-breakpoint
ALTER TABLE "notices" ADD COLUMN "updated_at" timestamp DEFAULT now() NOT NULL;--> statement-breakpoint
ALTER TABLE "users" ADD COLUMN "is_admin" boolean DEFAULT false NOT NULL;--> statement-breakpoint
ALTER TABLE "push_subscriptions" ADD CONSTRAINT "push_subscriptions_user_id_users_id_fk" FOREIGN KEY ("user_id") REFERENCES "public"."users"("id") ON DELETE cascade ON UPDATE no action;--> statement-breakpoint
CREATE INDEX "notices_status_published_idx" ON "notices" USING btree ("status","published_at");--> statement-breakpoint
ALTER TABLE "notices" ADD CONSTRAINT "notices_source_id_unique" UNIQUE("source_id");--> statement-breakpoint
ALTER TABLE "notices" ADD CONSTRAINT "notices_slug_unique" UNIQUE("slug");
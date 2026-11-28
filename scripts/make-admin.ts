/**
 * Grants admin access to an existing user by email. The user must have
 * signed in at least once already (so their row exists).
 *
 * Usage: npx tsx scripts/make-admin.ts someone@example.com
 */
import "./env";
import { eq } from "drizzle-orm";
import { db } from "../src/db";
import { users } from "../src/db/schema";

async function main() {
  const email = process.argv[2];
  if (!email) {
    console.error("Usage: npx tsx scripts/make-admin.ts <email>");
    process.exit(1);
  }

  const [updated] = await db
    .update(users)
    .set({ isAdmin: true })
    .where(eq(users.email, email))
    .returning({ id: users.id, email: users.email });

  if (!updated) {
    console.error(
      `No user with email ${email}. They need to sign in at least once first.`,
    );
    process.exit(1);
  }

  console.log(`✓ ${updated.email} is now an admin.`);
  process.exit(0);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});

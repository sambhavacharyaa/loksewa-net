import { defineConfig } from "drizzle-kit";
import { config } from "dotenv";

// Next.js convention is .env.local; dotenv's default only loads .env.
config({ path: ".env.local" });
config(); // fall back to .env if present (e.g. in CI/deploy)

export default defineConfig({
  out: "./drizzle",
  schema: "./src/db/schema.ts",
  dialect: "postgresql",
  dbCredentials: {
    url: process.env.DATABASE_URL!,
  },
});

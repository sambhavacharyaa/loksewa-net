/**
 * Side-effect-only env loader. Must be the FIRST import in any script that
 * also imports `../src/db` — ES module imports are evaluated in the order
 * they're declared, but each imported module's own top-level code runs
 * before the importing file's non-import statements do. Importing this
 * first guarantees DATABASE_URL etc. are set before src/db/index.ts reads
 * them.
 */
import { config } from "dotenv";

config({ path: ".env.local" });
config();

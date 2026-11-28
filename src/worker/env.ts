/**
 * Side-effect-only env loader — see scripts/env.ts for why this has to be
 * its own module imported first, rather than a function call in the
 * worker's own body: ES module imports (including ./queues, which reads
 * process.env at its own top level) are evaluated before any of the
 * importing file's non-import statements run.
 *
 * Local dev convenience only — in the real deploy (docker-compose.yml's
 * `worker` service) env vars come from `env_file: .env`, and these calls
 * are harmless no-ops when that file doesn't exist in the image.
 */
import { config } from "dotenv";

config({ path: ".env.local" });
config();

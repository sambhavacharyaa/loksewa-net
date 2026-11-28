/**
 * One-time: generates a VAPID keypair for web push. Run once, paste the
 * output into .env.local (and the VPS A .env for real deploys) as
 * VAPID_PUBLIC_KEY / VAPID_PRIVATE_KEY. The public key also needs to reach
 * the client bundle — see NEXT_PUBLIC_VAPID_PUBLIC_KEY below.
 *
 * Usage: npx tsx scripts/generate-vapid-keys.ts
 */
import { generateVAPIDKeys } from "web-push";

const keys = generateVAPIDKeys();
console.log("Add these to .env.local:\n");
console.log(`VAPID_PUBLIC_KEY="${keys.publicKey}"`);
console.log(`VAPID_PRIVATE_KEY="${keys.privateKey}"`);
console.log(`NEXT_PUBLIC_VAPID_PUBLIC_KEY="${keys.publicKey}"`);

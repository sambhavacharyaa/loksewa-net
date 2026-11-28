import createMiddleware from "next-intl/middleware";
import { routing } from "./i18n/routing";

export default createMiddleware(routing);

export const config = {
  // Match everything except Next internals, API routes, the admin panel
  // (internal tooling — never locale-prefixed or publicly indexed) and
  // static assets.
  matcher: ["/((?!api|admin|_next|_vercel|.*\\..*).*)"],
};

import { redirect } from "next/navigation";
import Link from "next/link";
import { auth } from "@/auth";
import "../globals.css";

/**
 * Internal tooling, not a public-facing page: no locale prefix (see
 * src/proxy.ts's matcher), no bottom nav, gated on users.isAdmin. Admin
 * status is hand-set directly in the DB — there's no self-service signup.
 */
export default async function AdminLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const session = await auth();

  if (!session?.user) {
    redirect("/ne/auth/sign-in");
  }
  if (!session.user.isAdmin) {
    return (
      <html lang="en">
        <body className="flex min-h-screen items-center justify-center bg-background p-6 font-sans text-foreground">
          <p className="text-sm text-muted">
            Signed in as {session.user.email}, but this account isn&apos;t an
            admin.
          </p>
        </body>
      </html>
    );
  }

  return (
    <html lang="en">
      <body className="bg-background font-sans text-foreground antialiased">
        <div className="mx-auto max-w-4xl p-6">
          <header className="mb-6 flex items-center justify-between border-b border-border pb-4">
            <div className="flex items-center gap-4">
              <span className="font-semibold">loksewa.net admin</span>
              <nav className="flex gap-3 text-sm text-muted">
                <Link href="/admin/review" className="hover:text-foreground">
                  Notices
                </Link>
                <Link href="/admin/questions" className="hover:text-foreground">
                  Questions
                </Link>
                <Link href="/admin/mocks" className="hover:text-foreground">
                  Mock tests
                </Link>
              </nav>
            </div>
            <span className="text-sm text-muted">{session.user.email}</span>
          </header>
          {children}
        </div>
      </body>
    </html>
  );
}

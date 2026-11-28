"use client";

import { useTranslations } from "next-intl";
import { Home, BookOpen, Trophy, User, SquareCheckBig } from "lucide-react";
import { Link, usePathname } from "@/i18n/navigation";
import { cn } from "@/lib/utils";

const ITEMS = [
  { href: "/", key: "home", Icon: Home },
  { href: "/quiz", key: "quiz", Icon: SquareCheckBig },
  { href: "/notes", key: "notes", Icon: BookOpen },
  { href: "/rank", key: "rank", Icon: Trophy },
  { href: "/you", key: "you", Icon: User },
] as const;

export function BottomNav() {
  const t = useTranslations("nav");
  const pathname = usePathname();

  return (
    <nav
      className="fixed inset-x-0 bottom-0 z-40 border-t border-border bg-surface/95 backdrop-blur supports-[backdrop-filter]:bg-surface/80 md:hidden"
      style={{
        paddingBottom: "env(safe-area-inset-bottom, 0px)",
      }}
      aria-label="Primary"
    >
      <div className="mx-auto grid max-w-[740px] grid-cols-5">
        {ITEMS.map(({ href, key, Icon }) => {
          const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
          return (
            <Link
              key={key}
              href={href}
              className={cn(
                "flex flex-col items-center gap-1 py-2 text-[11px] font-medium transition-colors",
                active ? "text-primary" : "text-muted",
              )}
              aria-current={active ? "page" : undefined}
            >
              <Icon className="h-5 w-5" strokeWidth={active ? 2.5 : 2} />
              {t(key)}
            </Link>
          );
        })}
      </div>
    </nav>
  );
}

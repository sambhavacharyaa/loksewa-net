import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import { ThemeToggle } from "./theme-toggle";
import { LocaleSwitch } from "./locale-switch";

export function Header() {
  const t = useTranslations("app");

  return (
    <header className="sticky top-0 z-40 border-b border-border bg-surface/95 backdrop-blur supports-[backdrop-filter]:bg-surface/80">
      <div
        className="mx-auto flex h-14 max-w-[740px] items-center gap-3 px-4"
        style={{
          paddingLeft: "max(1rem, env(safe-area-inset-left, 0px))",
          paddingRight: "max(1rem, env(safe-area-inset-right, 0px))",
        }}
      >
        <Link href="/" className="flex items-center gap-2">
          <span
            aria-hidden
            className="inline-block h-5 w-5 rounded-full bg-primary"
          />
          <span className="font-semibold tracking-tight">{t("name")}</span>
        </Link>
        <div className="flex-1" />
        <LocaleSwitch />
        <ThemeToggle />
      </div>
    </header>
  );
}

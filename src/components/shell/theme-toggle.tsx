"use client";

import { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";
import { cn } from "@/lib/utils";

type Theme = "light" | "dark" | "system";

function readStoredTheme(): Theme {
  try {
    const saved = localStorage.getItem("loksewa_theme");
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    // private browsing / blocked storage
  }
  return "system";
}

function resolveIsDark(theme: Theme): boolean {
  if (theme === "dark") return true;
  if (theme === "light") return false;
  return window.matchMedia("(prefers-color-scheme: dark)").matches;
}

function applyTheme(theme: Theme) {
  const root = document.documentElement;
  if (theme === "system") {
    root.removeAttribute("data-theme");
  } else {
    root.setAttribute("data-theme", theme);
  }
  try {
    localStorage.setItem("loksewa_theme", theme);
  } catch {
    // ignore
  }
}

export function ThemeToggle({ className }: { className?: string }) {
  // Server render (and the client's first hydration pass) always start
  // from `false` — reading localStorage/matchMedia during the lazy
  // initializer meant the client's first render could disagree with the
  // server's (whenever the OS was actually in dark mode), which is a real
  // hydration-mismatch bug, not a cosmetic one: React discards and
  // regenerates the whole header subtree on every such load. The real
  // preference is read only after mount, in the effect below, same as any
  // other browser-only state a server can't know.
  const [isDark, setIsDark] = useState(false);

  useEffect(() => {
    // Deliberately reading browser-only state (localStorage, matchMedia)
    // after mount, not during render — that deferral is the fix for the
    // hydration mismatch above, not an effect this rule's heuristic fits.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setIsDark(resolveIsDark(readStoredTheme()));
  }, []);

  function toggle() {
    const next: Theme = isDark ? "light" : "dark";
    setIsDark(next === "dark");
    applyTheme(next);
  }

  return (
    <button
      type="button"
      onClick={toggle}
      aria-label="Toggle theme"
      className={cn(
        "inline-flex h-9 w-9 items-center justify-center rounded-md border border-border bg-surface text-foreground transition-colors hover:bg-surface-2",
        className,
      )}
    >
      {isDark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
    </button>
  );
}

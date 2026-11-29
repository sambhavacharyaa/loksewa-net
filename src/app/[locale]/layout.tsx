import type { Metadata, Viewport } from "next";
import Script from "next/script";
import { Inter, Mukta } from "next/font/google";
import { NextIntlClientProvider, hasLocale } from "next-intl";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { notFound } from "next/navigation";
import { routing } from "@/i18n/routing";
import { Header } from "@/components/shell/header";
import { BottomNav } from "@/components/shell/bottom-nav";
import "../globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

const mukta = Mukta({
  subsets: ["devanagari", "latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-mukta",
  display: "swap",
});

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: "#014de8",
};

export function generateStaticParams() {
  return routing.locales.map((locale) => ({ locale }));
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "footer" });
  return {
    title: {
      default: "loksewa.net",
      template: "%s · loksewa.net",
    },
    description: t("tagline"),
    manifest: "/manifest.webmanifest",
    alternates: {
      languages: {
        ne: "/ne",
        en: "/en",
      },
    },
  };
}

export default async function LocaleLayout({
  children,
  params,
}: {
  children: React.ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  if (!hasLocale(routing.locales, locale)) {
    notFound();
  }
  setRequestLocale(locale);

  return (
    <html lang={locale} suppressHydrationWarning>
      <body
        className={`${inter.variable} ${mukta.variable} font-sans antialiased`}
      >
        {/* Blocking, synchronous, runs before first paint — an explicit
            theme choice (not "system") has to be applied here, not just
            inside ThemeToggle's mount effect, or it would only ever take
            effect after React hydrates: every reload would flash the
            wrong theme first, and a user who picked "dark" explicitly
            would see it silently revert to following the OS setting on
            their next visit, since nothing else sets this attribute on
            load. */}
        <Script
          id="apply-stored-theme"
          strategy="beforeInteractive"
          dangerouslySetInnerHTML={{
            __html: `(function(){try{var t=localStorage.getItem("loksewa_theme");if(t==="dark"||t==="light"){document.documentElement.setAttribute("data-theme",t);}}catch(e){}})();`,
          }}
        />
        <NextIntlClientProvider>
          <Header />
          <main className="mx-auto min-h-[calc(100vh-3.5rem)] max-w-[740px] pb-20 pt-4 pl-[max(1rem,env(safe-area-inset-left,0px))] pr-[max(1rem,env(safe-area-inset-right,0px))] md:pb-10">
            {children}
          </main>
          <BottomNav />
        </NextIntlClientProvider>
      </body>
    </html>
  );
}

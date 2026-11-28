"use client";

import { useState } from "react";
import { useTranslations } from "next-intl";
import { Flag } from "lucide-react";
import { reportPostOrComment } from "@/app/[locale]/p/actions";

export function ReportButton({
  contentType,
  contentId,
}: {
  contentType: "post" | "comment";
  contentId: string;
}) {
  const t = useTranslations("community");
  const [reported, setReported] = useState(false);

  if (reported) {
    return <span className="text-xs text-muted">{t("reportSent")}</span>;
  }

  return (
    <button
      type="button"
      onClick={() => {
        setReported(true);
        void reportPostOrComment(contentType, contentId);
      }}
      className="inline-flex items-center gap-1 text-xs text-muted hover:text-official"
    >
      <Flag className="h-3 w-3" />
      {t("report")}
    </button>
  );
}

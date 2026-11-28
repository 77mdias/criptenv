import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";

import { sidebarNav } from "@/components/docs/sidebar-nav";
import { localeAlternates } from "@/i18n/alternates";
import type { Locale } from "@/i18n/routing";

type Params = { params: Promise<{ locale: string }> };

/** Sidebar label and group label (keys under `docs`) for a docs path. */
export function docsTitleKeys(href: string): [item: string, group: string] {
  for (const group of sidebarNav) {
    const item = group.items?.find((entry) => entry.href === href);
    if (item) return [`sidebar.${item.titleKey}`, `sidebar.${group.titleKey}`];
  }
  throw new Error(`Docs page missing from the sidebar: ${href}`);
}

/**
 * `generateMetadata` for one docs page: its own title (the sidebar label) and
 * a self canonical with hreflang. Docs pages are client components and can't
 * export metadata, so each page folder has a pass-through `layout.tsx` that
 * exports this. `titleKey` (under `docs`) is for pages outside the sidebar.
 */
export function docsMetadata(href: string, titleKey?: string) {
  return async ({ params }: Params): Promise<Metadata> => {
    const { locale } = await params;
    const t = await getTranslations({ locale, namespace: "docs" });
    const title = titleKey
      ? t(titleKey)
      : docsTitleKeys(href).map((key) => t(key)).join(" · ");
    return {
      title: `${title} — CriptEnv Docs`,
      alternates: localeAlternates(locale as Locale, href),
    };
  };
}

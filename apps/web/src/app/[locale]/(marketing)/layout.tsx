import { getTranslations } from "next-intl/server";
import { MarketingHeader } from "@/components/layout/marketing-header";
import { FloatingBar } from "@/components/floating-bar/floating-bar";
import { SupportChat } from "@/components/support/support-chat";

// Fixed production URL on purpose: structured data must name the public site
// even in preview builds. sameAs ties the brand to the profiles Google already
// ranks for "criptenv" (GitHub, PyPI).
const SITE_URL = "https://criptenv.77mdevseven.tech";
const SAME_AS = [
  "https://github.com/77mdias/criptenv",
  "https://pypi.org/project/criptenv/",
];

export default async function MarketingLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const t = await getTranslations("common");
  return (
    <div className="min-h-screen bg-(--background) text-(--text-primary) overflow-x-hidden">
      <a
        href="#conteudo"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-100 focus:rounded-md focus:bg-(--accent) focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-(--accent-foreground)"
      >
        {t("a11y.skipToContent")}
      </a>
      <MarketingHeader />
      <FloatingBar />
      <main id="conteudo">{children}</main>
      <SupportChat />
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{
          __html: JSON.stringify({
            "@context": "https://schema.org",
            "@graph": [
              {
                "@type": "WebSite",
                "@id": `${SITE_URL}/#website`,
                name: "CriptEnv",
                alternateName: ["criptenv", "Cript Env"],
                url: `${SITE_URL}/`,
                publisher: { "@id": `${SITE_URL}/#organization` },
              },
              {
                "@type": "SoftwareApplication",
                "@id": `${SITE_URL}/#software`,
                name: "CriptEnv",
                applicationCategory: "DeveloperApplication",
                operatingSystem: "Web, macOS, Linux, Windows",
                description: t("meta.description"),
                url: `${SITE_URL}/`,
                sameAs: SAME_AS,
                publisher: { "@id": `${SITE_URL}/#organization` },
                offers: { "@type": "Offer", price: "0", priceCurrency: "USD" },
              },
              {
                "@type": "Organization",
                "@id": `${SITE_URL}/#organization`,
                name: "CriptEnv",
                url: `${SITE_URL}/`,
                logo: `${SITE_URL}/images/logocriptenv.png`,
                sameAs: SAME_AS,
              },
            ],
          }),
        }}
      />
    </div>
  );
}

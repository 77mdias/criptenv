"use client"

import { useEffect, useState } from "react"
import { useTranslations } from "next-intl"
import { ArrowRight, ShieldAlert } from "lucide-react"
import { Link } from "@/i18n/navigation"
import { Card } from "@/components/ui/card"
import { meApi } from "@/lib/api"
import type { OverviewResponse } from "@/lib/api"
import { highFindings } from "@/lib/security/posture"
import { useAuthStore } from "@/stores/auth"

// The rules graded high (spelled out so scripts/audit-i18n-keys.mjs resolves `rules.${...}`).
const HIGH_RULES = ["twoFactor", "expiredSecret"] as const

/** What the red counter next to "Security" in the menu is about, with the link that fixes each item. */
export function SecurityIssuesCard() {
  const t = useTranslations("dashboard.securityPage")
  const twoFactorEnabled = useAuthStore((state) => state.user?.two_factor_enabled)
  const [overview, setOverview] = useState<OverviewResponse | null>(null)

  useEffect(() => {
    let cancelled = false
    meApi
      .overview()
      .then((data) => !cancelled && setOverview(data))
      .catch(() => undefined) // the Security page reports the failure
    return () => {
      cancelled = true
    }
  }, [])

  const findings = overview ? highFindings(overview, twoFactorEnabled) : []
  if (findings.length === 0) return null

  return (
    <Card className="border-red-500/40 p-4 md:p-5">
      <div className="flex items-start gap-3">
        <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-red-500" aria-hidden />
        <div className="min-w-0 flex-1 space-y-3">
          <h2 className="text-sm font-semibold text-(--text-primary)">
            {t("issues", { count: findings.reduce((sum, finding) => sum + finding.count, 0) })}
          </h2>
          <ul className="space-y-3">
            {findings.map((finding) => {
              const rule = HIGH_RULES.find((item) => item === finding.rule)
              if (!rule) return null
              const links = finding.items ?? [{ label: t(`rules.${rule}.action`), href: finding.href }]
              return (
                <li key={rule} className="text-sm">
                  <p className="font-medium text-(--text-primary)">{t(`rules.${rule}.title`, { count: finding.count })}</p>
                  <p className="text-(--text-secondary)">{t(`rules.${rule}.body`)}</p>
                  {links.map((link) => (
                    <Link
                      key={`${link.href}:${link.label}`}
                      href={link.href}
                      className="mr-4 mt-1 inline-flex items-center gap-1 font-medium text-(--text-primary) underline underline-offset-4"
                    >
                      {link.label}
                      <ArrowRight className="h-3.5 w-3.5" aria-hidden />
                    </Link>
                  ))}
                </li>
              )
            })}
          </ul>
        </div>
      </div>
    </Card>
  )
}

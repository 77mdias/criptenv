// Plain module (no "use client"): server code reads this list to build each
// docs page's title, and values exported from a client module are opaque there.
import {
  BookOpen,
  Terminal,
  Code2,
  Shield,
  Puzzle,
  Package,
  Compass,
  type LucideIcon,
} from "lucide-react"

export interface SidebarItem {
  /** Key under the `docs.sidebar` namespace (e.g. "home.welcome"). */
  titleKey: string
  /** Group identifier (e.g. "home") — used to resolve the group label key. */
  groupKey?: string
  href?: string
  icon?: LucideIcon
  items?: SidebarItem[]
}

export const sidebarNav: SidebarItem[] = [
  {
    titleKey: "home.label",
    groupKey: "home",
    icon: Compass,
    items: [
      { titleKey: "home.welcome", href: "/docs" },
      { titleKey: "home.quickstart", href: "/docs/getting-started/quickstart" },
      { titleKey: "home.installation", href: "/docs/getting-started/installation" },
      { titleKey: "home.concepts", href: "/docs/getting-started/concepts" },
    ],
  },
  {
    titleKey: "cli.label",
    groupKey: "cli",
    icon: Terminal,
    items: [
      { titleKey: "cli.overview", href: "/docs/cli" },
      { titleKey: "cli.commands", href: "/docs/cli/commands" },
      { titleKey: "cli.configuration", href: "/docs/cli/configuration" },
    ],
  },
  {
    titleKey: "api.label",
    groupKey: "api",
    icon: Code2,
    items: [
      { titleKey: "api.overview", href: "/docs/api" },
      { titleKey: "api.authentication", href: "/docs/api/authentication" },
      { titleKey: "api.projects", href: "/docs/api/projects" },
      { titleKey: "api.environments", href: "/docs/api/environments" },
      { titleKey: "api.vault", href: "/docs/api/vault" },
      { titleKey: "api.members", href: "/docs/api/members" },
      { titleKey: "api.invites", href: "/docs/api/invites" },
      { titleKey: "api.audit", href: "/docs/api/audit" },
      { titleKey: "api.rotation", href: "/docs/api/rotation" },
      { titleKey: "api.integrations", href: "/docs/api/integrations" },
      { titleKey: "api.ciTokens", href: "/docs/api/ci-tokens" },
      { titleKey: "api.health", href: "/docs/api/health" },
    ],
  },
  {
    titleKey: "security.label",
    groupKey: "security",
    icon: Shield,
    items: [
      { titleKey: "security.overview", href: "/docs/security" },
      { titleKey: "security.encryption", href: "/docs/security/encryption" },
      { titleKey: "security.zeroKnowledge", href: "/docs/security/zero-knowledge" },
      { titleKey: "security.threatModel", href: "/docs/security/threat-model" },
    ],
  },
  {
    titleKey: "integrations.label",
    groupKey: "integrations",
    icon: Puzzle,
    items: [
      { titleKey: "integrations.overview", href: "/docs/integrations" },
      { titleKey: "integrations.githubAction", href: "/docs/integrations/github-action" },
      { titleKey: "integrations.vercel", href: "/docs/integrations/vercel" },
      { titleKey: "integrations.cloudflare", href: "/docs/integrations/cloudflare" },
      { titleKey: "integrations.railway", href: "/docs/integrations/railway" },
      { titleKey: "integrations.render", href: "/docs/integrations/render" },
    ],
  },
  {
    titleKey: "sdks.label",
    groupKey: "sdks",
    icon: Package,
    items: [
      { titleKey: "sdks.overview", href: "/docs/sdks" },
      { titleKey: "sdks.javascript", href: "/docs/sdks/javascript" },
      { titleKey: "sdks.python", href: "/docs/sdks/python" },
    ],
  },
  {
    titleKey: "guides.label",
    groupKey: "guides",
    icon: BookOpen,
    items: [
      { titleKey: "guides.firstProject", href: "/docs/guides/first-project" },
      { titleKey: "guides.teamSetup", href: "/docs/guides/team-setup" },
      { titleKey: "guides.cicd", href: "/docs/guides/cicd-setup" },
      { titleKey: "guides.secretRotation", href: "/docs/guides/secret-rotation" },
      { titleKey: "guides.migration", href: "/docs/guides/migration" },
    ],
  },
]

import { docsMetadata } from "@/lib/docs-metadata";

export const generateMetadata = docsMetadata("/docs/integrations/github-action");

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}

import { docsMetadata } from "@/lib/docs-metadata";

export const generateMetadata = docsMetadata("/docs/api/integrations");

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}

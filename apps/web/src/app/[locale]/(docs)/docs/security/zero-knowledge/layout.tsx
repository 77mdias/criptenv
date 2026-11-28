import { docsMetadata } from "@/lib/docs-metadata";

export const generateMetadata = docsMetadata("/docs/security/zero-knowledge");

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}

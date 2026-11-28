import { docsMetadata } from "@/lib/docs-metadata";

export const generateMetadata = docsMetadata("/docs/getting-started/installation");

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}

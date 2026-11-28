import { docsMetadata } from "@/lib/docs-metadata";

export const generateMetadata = docsMetadata("/docs/cli");

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}

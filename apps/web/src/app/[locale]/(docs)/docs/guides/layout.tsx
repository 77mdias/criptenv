import { docsMetadata } from "@/lib/docs-metadata";

export const generateMetadata = docsMetadata("/docs/guides", "sidebar.guides.label");

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}

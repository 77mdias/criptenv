import { docsMetadata } from "@/lib/docs-metadata";

export const generateMetadata = docsMetadata("/docs/sdks/python");

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}

"use client";

import { cn } from "@/lib/utils";
import { useUIStore } from "@/stores/ui";
import { SidebarNav } from "./sidebar-nav";
import { MobileSidebarNav } from "./mobile-sidebar-nav";
import { TopNav } from "./top-nav";
import { CommandPalette } from "@/components/shared/command-palette";
import { DashboardFloatingBar } from "./dashboard-floating-bar";
import { BillingNotice } from "./billing-notice";
import { Toaster } from "@/components/ui/toaster";

interface AppShellProps {
  children: React.ReactNode;
  breadcrumbs?: { label: string; href: string }[];
}

function AppShell({ children, breadcrumbs }: AppShellProps) {
  const { desktopSidebarOpen } = useUIStore();

  return (
    <div className="min-h-screen bg-(--background-subtle) overflow-x-hidden">
      {/* Sidebar */}
      <SidebarNav />
      <MobileSidebarNav />
      <DashboardFloatingBar />

      {/* Main content */}
      <div
        className={cn(
          "transition-[margin] duration-300 ease-out motion-reduce:transition-none",
          desktopSidebarOpen ? "lg:ml-60" : "lg:ml-0",
        )}
      >
        <TopNav breadcrumbs={breadcrumbs} />
        <BillingNotice />
        <main className={cn("p-6", !desktopSidebarOpen && "lg:pl-24")}>
          {/* A page opts out of the reading width with data-layout="wide" (e.g. the personal vault). */}
          <div className="mx-auto max-w-6xl has-[[data-layout=wide]]:max-w-none">{children}</div>
        </main>
      </div>
      <CommandPalette />
      <Toaster />
    </div>
  );
}

export { AppShell };

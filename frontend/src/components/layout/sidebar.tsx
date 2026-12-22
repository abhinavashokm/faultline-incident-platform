"use client";

import React from "react";
import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import {
  LayoutDashboard,
  AlertOctagon,
  Gauge,
  Bell,
  BookOpen,
  Flame,
  X,
  Server,
  // Package,
} from "lucide-react";
import { Logo, LogoMark } from "@/components/brand/logo";
import { cn } from "@/lib/utils";
import { useListProjects } from "@/features/projects/hooks";

interface NavItem {
  name: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
}

interface SidebarProps {
  workspaceSlug: string;
  workspaceName: string;
  isMobileOpen: boolean;
  onMobileClose: () => void;
  pendingDestination: string | null;
  onNavigate: (href: string) => void;
}

export function Sidebar({
  workspaceSlug,
  workspaceName,
  isMobileOpen,
  onMobileClose,
  pendingDestination,
  onNavigate,
}: SidebarProps) {
  const pathname = usePathname();
  const params = useParams();
  const { data: projects } = useListProjects();

  const routeProjectSlug = params?.projectSlug as string | undefined;
  const currentProjectSlug = routeProjectSlug || (projects && projects[0]?.slug) || "";

  const basePrefix = currentProjectSlug
    ? `/${workspaceSlug}/${currentProjectSlug}`
    : `/${workspaceSlug}`;

  function handleLinkClick(event: React.MouseEvent<HTMLAnchorElement>, href: string) {
    if (
      event.defaultPrevented ||
      event.button !== 0 ||
      event.metaKey ||
      event.ctrlKey ||
      event.shiftKey ||
      event.altKey
    ) {
      return;
    }

    onMobileClose();
    if (href === pathname && !pendingDestination) return;

    event.preventDefault();
    onNavigate(href);
  }

  const navItems: NavItem[] = [
    {
      name: "Overview",
      href: `${basePrefix}/overview`,
      icon: LayoutDashboard,
    },
    {
      name: "Issues",
      href: `${basePrefix}/issues`,
      icon: AlertOctagon,
    },
    {
      name: "Performance",
      href: `${basePrefix}/performance`,
      icon: Gauge,
    },
    // {
    //   name: "Releases",
    //   href: currentProjectSlug ? `${basePrefix}/releases` : `/${workspaceSlug}/projects`,
    //   icon: Package,
    // },
    {
      name: "Alerts",
      href: `${basePrefix}/alerts`,
      icon: Bell,
    },
    {
      name: "Incidents",
      href: currentProjectSlug ? `${basePrefix}/incidents` : `/${workspaceSlug}/projects`,
      icon: Flame,
    },
    {
      name: "Runbooks",
      href: currentProjectSlug ? `${basePrefix}/runbooks` : `/${workspaceSlug}/projects`,
      icon: BookOpen,
    },
  ];

  return (
    <>
      {/* Mobile Backdrop */}
      {isMobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/40 backdrop-blur-sm lg:hidden"
          onClick={onMobileClose}
        />
      )}

      {/* Sidebar Container:
          - Desktop: fixed 240px width (w-60)
          - Tablet: 56px icon rail (md:w-14 lg:w-60)
          - Mobile: off-canvas drawer (fixed inset-y-0 left-0 -translate-x-full lg:translate-x-0)
      */}
      <aside
        className={cn(
          "fixed top-0 bottom-0 left-0 z-50 flex flex-col border-r border-border bg-card transition-all duration-200 ease-in-out select-none",
          // Mobile state
          isMobileOpen ? "translate-x-0 w-60 shadow-level-3" : "-translate-x-full",
          // Tablet & Desktop state
          "md:translate-x-0 md:w-14 lg:w-60",
        )}
      >
        {/* Brand Header */}
        <div className="flex h-14 items-center justify-between px-3.5 border-b border-border">
          <Link
            href={`${basePrefix}/overview`}
            onClick={(event) => handleLinkClick(event, `${basePrefix}/overview`)}
            className="flex items-center gap-2.5 overflow-hidden"
          >
            {/* Expanded on mobile and desktop, mark only on tablet */}
            <div className="md:hidden lg:block">
              <Logo size={24} />
            </div>
            <div className="hidden md:block lg:hidden">
              <LogoMark size={24} />
            </div>
          </Link>

          {/* Mobile close button */}
          <button
            type="button"
            onClick={onMobileClose}
            className="p-1 rounded text-text-muted hover:text-text-primary md:hidden"
            aria-label="Close menu"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Navigation Items */}
        <nav className="flex-1 space-y-1 p-2 overflow-y-auto">
          {navItems.map((item) => {
            const Icon = item.icon;
            const isActive = pendingDestination
              ? pendingDestination === item.href
              : (Boolean(routeProjectSlug) &&
                  (pathname === item.href || pathname.startsWith(`${item.href}/`))) ||
                (item.href.endsWith("/overview") && pathname === `/${workspaceSlug}`);

            return (
              <Link
                key={item.name}
                href={item.href}
                onClick={(event) => handleLinkClick(event, item.href)}
                className={cn(
                  "group flex items-center gap-3 rounded-md px-2.5 py-2 text-body-sm font-medium transition-colors md:justify-center md:px-0 lg:justify-start lg:px-2.5",
                  isActive
                    ? "bg-primary-tint text-primary font-semibold"
                    : "text-text-secondary hover:bg-canvas hover:text-text-primary",
                )}
                aria-current={isActive ? "page" : undefined}
                title={item.name}
              >
                <Icon
                  className={cn(
                    "h-4 w-4 shrink-0 transition-colors",
                    isActive ? "text-primary" : "text-text-secondary group-hover:text-text-primary",
                  )}
                />

                {/* Text visible in expanded mode (desktop & mobile drawer) */}
                <span className="truncate md:hidden lg:inline">{item.name}</span>
              </Link>
            );
          })}
        </nav>

        {/* Workspace Footer Indicator */}
        <div className="p-3 border-t border-border bg-canvas/50">
          <div className="flex items-center gap-2.5">
            <div className="h-7 w-7 rounded bg-card border border-border flex items-center justify-center text-primary shrink-0 shadow-level-1">
              <Server className="h-3.5 w-3.5" />
            </div>
            <div className="min-w-0 flex-1 md:hidden lg:block">
              <div className="text-label-md font-semibold text-text-primary truncate">
                {workspaceName}
              </div>
            </div>
          </div>
        </div>
      </aside>
    </>
  );
}

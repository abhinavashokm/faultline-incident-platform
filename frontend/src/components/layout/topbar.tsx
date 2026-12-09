"use client";

import React, { useState, useRef, useEffect } from "react";
import Link from "next/link";
import { useRouter, usePathname, useParams } from "next/navigation";
import {
  Menu,
  Search,
  ChevronDown,
  Building2,
  FolderOpen,
  FolderKanban,
  Plus,
  User,
  LogOut,
  Settings,
  Bell,
  Moon,
  Sun,
  ShieldCheck,
  Loader2,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectSeparator,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { startNavigationProgress } from "@/components/layout/navigation-progress";
import { useListProjects } from "@/features/projects/hooks";
import { useCurrentUser } from "@/features/auth/hooks";
import { useAuth } from "@/features/auth/auth-context";

interface TopbarProps {
  workspaceSlug: string;
  workspaceName: string;
  onMobileMenuToggle: () => void;
  onNavigate?: (href: string) => void;
}

export function Topbar({ workspaceSlug, workspaceName, onMobileMenuToggle, onNavigate }: TopbarProps) {
  const router = useRouter();
  const pathname = usePathname();
  const params = useParams();
  const urlProjectSlug = params?.projectSlug as string | undefined;

  const { data: projects, isLoading: projectsLoading } = useListProjects();
  const { data: currentUser, isLoading: userLoading } = useCurrentUser();
  const { logout } = useAuth();
  const [selectedProject, setSelectedProject] = useState<string>(urlProjectSlug || "");
  const [projectSelectOpen, setProjectSelectOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [isDark, setIsDark] = useState(false);
  const userMenuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (urlProjectSlug) {
      setSelectedProject(urlProjectSlug);
    } else if (projects && projects.length > 0) {
      // If no project is in the URL and no project is selected (or selected one isn't in projects), select the first project
      const exists = projects.some((p) => p.slug === selectedProject);
      if (!selectedProject || !exists) {
        setSelectedProject(projects[0].slug);
      }
    } else if (projects && projects.length === 0) {
      setSelectedProject("");
    }
  }, [projects, selectedProject, urlProjectSlug]);

  const navigateTo = (href: string) => {
    if (onNavigate) {
      onNavigate(href);
    } else {
      router.push(href);
    }
  };

  const handleProjectChange = (newSlug: string) => {
    setSelectedProject(newSlug);
    if (!workspaceSlug) return;

    if (urlProjectSlug) {
      // Replace the projectSlug segment in the current URL path
      const currentPrefix = `/${workspaceSlug}/${urlProjectSlug}`;
      const newPrefix = `/${workspaceSlug}/${newSlug}`;
      if (pathname.startsWith(currentPrefix)) {
        const remainingPath = pathname.slice(currentPrefix.length);
        navigateTo(`${newPrefix}${remainingPath}`);
        return;
      }
    }
    // Default fallback to overview of the selected project
    navigateTo(`/${workspaceSlug}/${newSlug}/overview`);
  };

  useEffect(() => {
    if (!userMenuOpen) return;

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setUserMenuOpen(false);
      }
    };

    const handleMouseDown = (event: MouseEvent) => {
      if (userMenuRef.current && !userMenuRef.current.contains(event.target as Node)) {
        setUserMenuOpen(false);
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    document.addEventListener("mousedown", handleMouseDown);

    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.removeEventListener("mousedown", handleMouseDown);
    };
  }, [userMenuOpen]);

  const toggleDarkMode = () => {
    if (typeof document !== "undefined") {
      document.documentElement.classList.toggle("dark");
      setIsDark(!isDark);
    }
  };

  const handleLogout = async () => {
    if (isLoggingOut) return;
    setIsLoggingOut(true);
    try {
      await logout();
    } finally {
      setIsLoggingOut(false);
    }
  };

  const getInitials = (name?: string) => {
    if (!name) return "U";
    const parts = name.trim().split(/\s+/);
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
  };

  const onNewProject = () => {
    setProjectSelectOpen(false);
    startNavigationProgress();
    router.push(`/${workspaceSlug}/projects/new`);
  };

  const onManageProjects = () => {
    setProjectSelectOpen(false);
    startNavigationProgress();
    router.push(`/${workspaceSlug}/projects`);
  };

  return (
    <header className="sticky top-0 z-30 flex h-14 w-full items-center justify-between border-b border-border bg-card px-4">
      {/* Left: Mobile trigger & Selectors */}
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onMobileMenuToggle}
          className="p-1.5 rounded-md text-text-secondary hover:bg-canvas hover:text-text-primary md:hidden"
          aria-label="Toggle navigation menu"
        >
          <Menu className="h-5 w-5" />
        </button>

        {/* Workspace Switcher */}
        <div className="flex items-center gap-1.5">
          <div className="hidden sm:flex items-center gap-2 px-2.5 py-1.5 text-body-sm text-text-primary">
            <Building2 className="h-3.5 w-3.5 text-primary" />
            <span className="font-semibold">{workspaceName}</span>
          </div>

          <span className="text-border hidden sm:inline">/</span>

          {/* Project Selector */}
          <div className="w-36 sm:w-44">
            <Select
              value={selectedProject}
              onValueChange={handleProjectChange}
              open={projectSelectOpen}
              onOpenChange={setProjectSelectOpen}
            >
              <SelectTrigger className="h-8 text-label-md bg-canvas">
                <div className="flex items-center gap-1.5 truncate">
                  <FolderOpen className="h-3.5 w-3.5 text-text-muted shrink-0" />
                  <SelectValue placeholder="Project" />
                </div>
              </SelectTrigger>
              <SelectContent>
                {projectsLoading && (
                  <div className="py-2 px-3 text-body-sm text-text-muted">
                    Loading projects...
                  </div>
                )}
                {!projectsLoading && (!projects || projects.length === 0) && (
                  <div className="py-2 px-3 text-body-sm text-text-muted">
                    No projects found
                  </div>
                )}
                {projects?.map((project) => (
                  <SelectItem key={project.id} value={project.slug}>
                    {project.name}
                  </SelectItem>
                ))}
                <SelectSeparator />
                <button
                  type="button"
                  onClick={onNewProject}
                  className="relative flex w-full cursor-pointer select-none items-center rounded-sm py-1.5 px-2 text-body-sm text-text-secondary outline-none hover:bg-canvas hover:text-text-primary transition-colors"
                >
                  <Plus className="mr-2 h-4 w-4 text-text-muted shrink-0" />
                  <span>New project</span>
                </button>
                <button
                  type="button"
                  onClick={onManageProjects}
                  className="relative flex w-full cursor-pointer select-none items-center rounded-sm py-1.5 px-2 text-body-sm text-text-secondary outline-none hover:bg-canvas hover:text-text-primary transition-colors"
                >
                  <FolderKanban className="mr-2 h-4 w-4 text-text-muted shrink-0" />
                  <span>Manage projects</span>
                </button>
              </SelectContent>
            </Select>
          </div>
        </div>
      </div>

      {/* Middle: Global Search Bar with ⌘K chip */}
      <div className="hidden md:flex flex-1 max-w-md mx-4">
        <div className="relative w-full">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-text-muted" />
          <input
            type="text"
            aria-label="Search"
            placeholder="Search issues, traces, and releases"
            className="w-full h-8 pl-8 pr-12 rounded-md border border-border bg-canvas text-body-sm text-text-primary placeholder:text-text-muted focus:border-primary focus:ring-2 focus:ring-primary-subdued focus:outline-none transition-all"
          />
          <kbd className="absolute right-2 top-1/2 -translate-y-1/2 pointer-events-none inline-flex h-5 select-none items-center gap-0.5 rounded border border-border bg-card px-1.5 font-mono text-[10px] font-medium text-text-muted shadow-level-1">
            ⌘K
          </kbd>
        </div>
      </div>

      {/* Right: Actions, Notifications, User Menu */}
      <div className="flex items-center gap-2 sm:gap-3">
        <button
          type="button"
          onClick={toggleDarkMode}
          className="p-1.5 rounded-md text-text-secondary hover:bg-canvas hover:text-text-primary transition-colors"
          title="Toggle color theme"
          aria-label="Toggle theme"
        >
          {isDark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
        </button>

        <button
          type="button"
          className="relative p-1.5 rounded-md text-text-secondary hover:bg-canvas hover:text-text-primary transition-colors"
          aria-label="View notifications"
        >
          <Bell className="h-4 w-4" />
          <span className="absolute top-1 right-1 h-2 w-2 rounded-full bg-error" />
        </button>

        {/* User Menu Dropdown Trigger */}
        <div className="relative" ref={userMenuRef}>
          <button
            type="button"
            onClick={() => setUserMenuOpen(!userMenuOpen)}
            className="flex items-center gap-2 p-1 rounded-md hover:bg-canvas border border-transparent hover:border-border transition-all"
            aria-expanded={userMenuOpen}
          >
            <div className="h-7 w-7 rounded-full bg-primary-tint border border-primary/20 flex items-center justify-center text-primary font-semibold text-[12px] font-mono">
              {userLoading ? "..." : getInitials(currentUser?.full_name)}
            </div>
            <div className="hidden lg:flex flex-col text-left">
              <span className="text-label-md font-semibold text-text-primary leading-none">
                {currentUser?.full_name ?? "User"}
              </span>
            </div>
            <ChevronDown className="h-3.5 w-3.5 text-text-muted hidden sm:block" />
          </button>

          {/* User Menu Popover */}
          {userMenuOpen && (
            <div
              className="absolute right-0 mt-2 w-56 rounded-md border border-border bg-card p-1 shadow-level-3 z-50 animate-in fade-in-0 zoom-in-95"
              onClick={() => setUserMenuOpen(false)}
            >
              <div className="p-2 border-b border-border">
                <p className="text-label-md font-semibold text-text-primary">
                  {currentUser?.full_name ?? "User"}
                </p>
                <p className="text-[11px] font-mono text-text-muted truncate">
                  {currentUser?.email ?? ""}
                </p>
              </div>

              <div className="py-1">
                <Link
                  href={`/${workspaceSlug}/projects`}
                  className="flex items-center gap-2 px-2.5 py-1.5 rounded text-body-sm text-text-secondary hover:bg-canvas hover:text-text-primary"
                >
                  <FolderKanban className="h-4 w-4 text-text-muted" />
                  <span>Manage Projects</span>
                </Link>
                <Link
                  href={`/${workspaceSlug}/settings`}
                  className="flex items-center gap-2 px-2.5 py-1.5 rounded text-body-sm text-text-secondary hover:bg-canvas hover:text-text-primary"
                >
                  <Settings className="h-4 w-4 text-text-muted" />
                  <span>Workspace Settings</span>
                </Link>
                <Link
                  href={`/${workspaceSlug}/profile`}
                  className="flex items-center gap-2 px-2.5 py-1.5 rounded text-body-sm text-text-secondary hover:bg-canvas hover:text-text-primary"
                >
                  <User className="h-4 w-4 text-text-muted" />
                  <span>Personal Settings</span>
                </Link>
              </div>

              <div className="p-1 border-t border-border">
                <button
                  type="button"
                  disabled={isLoggingOut}
                  onClick={(e) => {
                    e.stopPropagation();
                    void handleLogout();
                  }}
                  className="w-full flex items-center gap-2 px-2.5 py-1.5 rounded text-body-sm text-error hover:bg-error-container/40 disabled:opacity-50 disabled:pointer-events-none"
                >
                  {isLoggingOut ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <LogOut className="h-4 w-4" />
                  )}
                  <span>{isLoggingOut ? "Logging out…" : "Log out"}</span>
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}

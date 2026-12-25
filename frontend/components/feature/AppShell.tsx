"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  LayoutGrid,
  FileText,
  BarChart3,
  Settings,
  LogOut,
  Menu,
  X,
  Zap,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useAuth } from "@/lib/auth/context";
import { useCredits } from "@/lib/api/hooks";
import { ThemeToggle } from "./ThemeToggle";

const NAV = [
  { href: "/app", label: "Feed", icon: LayoutGrid, exact: true },
  { href: "/app/proposals", label: "Proposals", icon: FileText, exact: false },
  { href: "/app/dashboard", label: "Dashboard", icon: BarChart3, exact: false },
  { href: "/app/settings", label: "Settings", icon: Settings, exact: false },
];

function isActive(pathname: string, href: string, exact: boolean) {
  return exact ? pathname === href : pathname.startsWith(href);
}

function CreditsPill() {
  const { data } = useCredits();
  return (
    <Link
      href="/app/settings"
      className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surface px-3 py-1 text-small text-text hover:border-accent"
      title="Draft credits remaining this month"
    >
      <Zap className="h-3.5 w-3.5 text-accent" aria-hidden />
      <span className="tabular-nums">
        {data ? data.drafts_remaining : "—"}
      </span>
      <span className="text-text-muted">left</span>
    </Link>
  );
}

function UserMenu() {
  const { user, logout } = useAuth();
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, []);

  const initial = user?.email?.[0]?.toUpperCase() ?? "?";

  return (
    <div className="relative" ref={ref}>
      <button
        onClick={() => setOpen((o) => !o)}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label="Account menu"
        className="flex h-9 w-9 items-center justify-center rounded-full bg-accent-tint text-small font-semibold text-text focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)]"
      >
        {initial}
      </button>
      {open && (
        <div
          role="menu"
          className="absolute right-0 top-11 z-20 w-56 rounded-md border border-border bg-surface p-1 shadow-e2"
        >
          <div className="truncate px-3 py-2 text-small text-text-muted">
            {user?.email}
          </div>
          <Link
            href="/app/settings"
            role="menuitem"
            onClick={() => setOpen(false)}
            className="flex items-center gap-2 rounded-sm px-3 py-2 text-small text-text hover:bg-surface-2"
          >
            <Settings className="h-4 w-4" aria-hidden /> Settings
          </Link>
          <button
            role="menuitem"
            onClick={() => logout()}
            className="flex w-full items-center gap-2 rounded-sm px-3 py-2 text-small text-text hover:bg-surface-2"
          >
            <LogOut className="h-4 w-4" aria-hidden /> Log out
          </button>
        </div>
      )}
    </div>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);

  // Close the mobile drawer on navigation.
  useEffect(() => setMobileOpen(false), [pathname]);

  const navLinks = (
    <nav className="flex flex-col gap-1">
      {NAV.map((item) => {
        const active = isActive(pathname, item.href, item.exact);
        return (
          <Link
            key={item.href}
            href={item.href}
            className={cn(
              "flex items-center gap-3 rounded-sm border-l-2 px-3 py-2 text-small",
              active
                ? "border-accent bg-accent-tint font-medium text-accent"
                : "border-transparent text-text-muted hover:bg-surface-2 hover:text-text",
            )}
          >
            <item.icon className="h-4 w-4" aria-hidden />
            {item.label}
          </Link>
        );
      })}
    </nav>
  );

  return (
    <div className="min-h-screen bg-bg text-text">
      {/* Top bar */}
      <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-border bg-surface px-4">
        <div className="flex items-center gap-3">
          <button
            onClick={() => setMobileOpen((o) => !o)}
            aria-label="Toggle navigation"
            className="flex h-9 w-9 items-center justify-center rounded-sm text-text-muted hover:bg-surface-2 lg:hidden"
          >
            {mobileOpen ? (
              <X className="h-5 w-5" aria-hidden />
            ) : (
              <Menu className="h-5 w-5" aria-hidden />
            )}
          </button>
          <Link href="/app" className="text-h3 font-bold text-brand-orange">
            GigPilot
          </Link>
        </div>
        <div className="flex items-center gap-2">
          <CreditsPill />
          <ThemeToggle />
          <UserMenu />
        </div>
      </header>

      <div className="mx-auto flex max-w-content">
        {/* Desktop sidebar */}
        <aside className="sticky top-14 hidden h-[calc(100vh-3.5rem)] w-56 shrink-0 border-r border-border p-3 lg:block">
          {navLinks}
        </aside>

        {/* Mobile drawer */}
        {mobileOpen && (
          <>
            <div
              className="fixed inset-0 top-14 z-20 bg-black/50 lg:hidden"
              onClick={() => setMobileOpen(false)}
              aria-hidden
            />
            <aside className="fixed left-0 top-14 z-30 h-[calc(100vh-3.5rem)] w-64 border-r border-border bg-surface p-3 lg:hidden">
              {navLinks}
            </aside>
          </>
        )}

        <main className="min-w-0 flex-1 p-4 sm:p-6">{children}</main>
      </div>
    </div>
  );
}

"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { ChevronDown, LogIn, LogOut, User as UserIcon, Users } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useVoace } from "@/lib/store";

const TABS = [
  { key: "setup", label: "Setup", href: "/setup" },
  { key: "rehearse", label: "Rehearse", href: "/rehearse" },
  { key: "report", label: "Report", href: "/report" },
  { key: "progress", label: "Progress", href: "/progress" },
] as const;

export function Navbar() {
  const pathname = usePathname() || "/setup";
  const router = useRouter();
  const { user, lastReport, logout } = useVoace();
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const close = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, []);

  const activeKey = pathname.startsWith("/rehearse")
    ? "rehearse"
    : pathname.startsWith("/report")
      ? "report"
      : pathname.startsWith("/progress")
        ? "progress"
        : pathname.startsWith("/login")
          ? ""
          : "setup";

  const reportHref = lastReport?.id ? `/report?id=${lastReport.id}` : "/report";

  return (
    <header className="no-print sticky top-0 z-30 w-full bg-[var(--surface-page)]">
      {/* Top 10px indigo brand strip from Figma Navbar */}
      <div className="h-[10px] w-full bg-[var(--brand-primary)]" />

      <div className="border-b border-[var(--border-default)]">
        <div className="mx-auto flex h-[86px] max-w-[1440px] items-center justify-between gap-4 px-6 lg:px-14">
          {/* Exact Figma Logo SVG */}
          <Link href="/setup" className="flex items-center gap-3 transition-opacity hover:opacity-85">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src="/logo.svg" alt="Voace" width={37} height={45} className="h-[44px] w-[37px] shrink-0" />
          </Link>

          <div className="flex items-center gap-4">
            {/* Pill Tab Bar matching Figma 7:132 */}
            <nav
              aria-label="Primary"
              className="flex items-center gap-1.5 rounded-full border border-[var(--border-strong)] p-[6px] sm:gap-2.5"
            >
              {TABS.map((tab) => {
                const isActive = activeKey === tab.key;
                const href = tab.key === "report" ? reportHref : tab.href;
                return (
                  <Link
                    key={tab.key}
                    href={href}
                    className={`rounded-full px-4 py-1.5 text-[15px] font-medium leading-[1.2] transition-all sm:px-5 sm:text-[17px] ${
                      isActive
                        ? "nav-active-glow border border-[var(--brand-primary)] text-[var(--brand-primary)]"
                        : "border border-transparent text-[var(--text-secondary)] hover:bg-[var(--surface-subtle)] hover:text-[var(--text-primary)]"
                    }`}
                  >
                    {tab.label}
                  </Link>
                );
              })}
            </nav>

            {/* Local Profile / Guest menu */}
            <div className="relative" ref={menuRef}>
              {user ? (
                <>
                  <button
                    type="button"
                    onClick={() => setMenuOpen((o) => !o)}
                    className="flex h-[44px] items-center gap-2 rounded-full border border-[var(--border-default)] bg-[var(--surface-subtle)] px-3.5 text-[14px] font-medium text-[var(--text-primary)] transition-colors hover:border-[var(--brand-primary)]"
                  >
                    <span className="flex h-7 w-7 items-center justify-center rounded-full bg-[var(--brand-primary)] text-[12px] font-semibold text-white">
                      {user.name.slice(0, 1).toUpperCase()}
                    </span>
                    <span className="hidden max-w-[110px] truncate md:inline">{user.name.split(" ")[0]}</span>
                    <ChevronDown className="h-4 w-4 text-[var(--text-secondary)]" />
                  </button>

                  {menuOpen && (
                    <div className="card-elevated absolute right-0 mt-2 w-56 rounded-2xl border border-[var(--border-default)] bg-white p-2">
                      <div className="border-b border-[var(--border-default)] px-3 py-2">
                        <p className="truncate text-[14px] font-semibold text-[var(--text-primary)]">{user.name}</p>
                        <p className="text-[12px] text-[var(--text-tertiary)]">Local profile</p>
                      </div>
                      <button
                        type="button"
                        onClick={() => {
                          setMenuOpen(false);
                          router.push("/login");
                        }}
                        className="mt-1 flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left text-[13px] font-medium text-[var(--text-secondary)] hover:bg-[var(--surface-subtle)] hover:text-[var(--text-primary)]"
                      >
                        <Users className="h-4 w-4" /> Switch profile
                      </button>
                      <button
                        type="button"
                        onClick={async () => {
                          setMenuOpen(false);
                          await logout();
                          router.push("/setup");
                        }}
                        className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-left text-[13px] font-medium text-[var(--status-alert-text)] hover:bg-[var(--status-alert-soft)]"
                      >
                        <LogOut className="h-4 w-4" /> Switch to guest mode
                      </button>
                    </div>
                  )}
                </>
              ) : (
                <Link
                  href="/login"
                  className="flex h-[44px] items-center gap-2 rounded-full border border-[var(--border-default)] bg-white px-4 text-[14px] font-semibold text-[var(--brand-primary)] transition-colors hover:bg-[var(--brand-accent-soft)]"
                >
                  <LogIn className="h-4 w-4" />
                  <span className="hidden sm:inline">Profiles</span>
                </Link>
              )}
            </div>
          </div>
        </div>
      </div>
    </header>
  );
}

export function ProfileBadge() {
  const { user } = useVoace();
  if (user) return null;
  return (
    <div className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--border-default)] bg-[var(--brand-accent-soft)] px-4 py-2.5 text-[13px] text-[var(--brand-primary)]">
      <div className="flex items-center gap-2">
        <UserIcon className="h-4 w-4 shrink-0" />
        <span>
          <strong>Guest mode:</strong> you can rehearse and download reports right away. Pick a local profile to save
          your talks, slides, and progress on this device.
        </span>
      </div>
      <Link
        href="/login"
        className="rounded-full bg-[var(--brand-primary)] px-3.5 py-1 text-[12px] font-semibold text-white hover:opacity-90"
      >
        Choose profile
      </Link>
    </div>
  );
}

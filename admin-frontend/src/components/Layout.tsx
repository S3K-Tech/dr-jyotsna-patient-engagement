import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";
import { can, PRIMARY_NAV, SETTINGS_NAV, roleLabel, visibleNav } from "../lib/access";
import { rememberSectionLocation, sectionTarget } from "../lib/campaignState";
import { api } from "../services/api";
import type { ConversationOverview } from "../types";

// Sections whose sidebar link returns to the last place visited in them.
const REMEMBERED_SECTIONS = new Set(["/campaigns"]);

const ICON_PATHS: Record<string, React.ReactNode> = {
  home: (
    <>
      <path d="M3 10.5 12 3l9 7.5" />
      <path d="M5 9.5V21h14V9.5" />
      <path d="M10 21v-6h4v6" />
    </>
  ),
  user: (
    <>
      <circle cx="12" cy="8" r="4" />
      <path d="M4 21a8 8 0 0 1 16 0" />
    </>
  ),
  megaphone: (
    <>
      <path d="M3 11v2a1 1 0 0 0 1 1h3l6 4V6L7 10H4a1 1 0 0 0-1 1Z" />
      <path d="M17 9a4 4 0 0 1 0 6" />
    </>
  ),
  message: <path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12Z" />,
  chart: (
    <>
      <path d="M4 20V10" />
      <path d="M10 20V4" />
      <path d="M16 20v-7" />
      <path d="M3 20h18" />
    </>
  ),
  help: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6V14" />
      <path d="M12 17h.01" />
    </>
  ),
  image: (
    <>
      <rect x="3" y="4" width="18" height="16" rx="2" />
      <circle cx="9" cy="10" r="1.5" />
      <path d="m21 16-5-5-9 9" />
    </>
  ),
  file: (
    <>
      <path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8Z" />
      <path d="M14 3v5h5" />
      <path d="M9 13h6M9 17h6" />
    </>
  ),
  calendar: (
    <>
      <rect x="3" y="4" width="18" height="18" rx="2" />
      <path d="M16 2v4" />
      <path d="M8 2v4" />
      <path d="M3 10h18" />
    </>
  ),
  settings: (
    <>
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1Z" />
    </>
  ),
  chevron: <path d="m9 6 6 6-6 6" />,
};

function NavIcon({ name, className = "h-[18px] w-[18px]" }: { name: string; className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={`shrink-0 ${className}`}
      aria-hidden="true"
    >
      {ICON_PATHS[name]}
    </svg>
  );
}

const linkFocus = "outline-none transition-colors focus-visible:ring-1 focus-visible:ring-white/30 active:bg-white/20";
const navItem = (isActive: boolean) =>
  `flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm ${linkFocus} ${
    isActive ? "bg-white/20 font-medium text-white" : "text-paper/75 hover:bg-white/10"
  }`;

export function Layout() {
  const { admin, logout } = useAuth();
  const { pathname, search } = useLocation();
  const primaryLinks = visibleNav(admin, PRIMARY_NAV);
  const settingsLinks = visibleNav(admin, SETTINGS_NAV);
  const inSettings = settingsLinks.some(({ to }) => pathname.startsWith(to));
  const [settingsOpen, setSettingsOpen] = useState(inSettings);
  const [needsAttention, setNeedsAttention] = useState(0);

  useEffect(() => {
    if (inSettings) setSettingsOpen(true);
  }, [inSettings]);

  useEffect(() => {
    if (!can(admin, "conversations.view")) return;
    let cancelled = false;
    api<ConversationOverview>("/api/conversations/overview")
      .then((result) => {
        if (!cancelled) setNeedsAttention(result.needs_attention);
      })
      .catch(() => {
        if (!cancelled) setNeedsAttention(0);
      });
    return () => {
      cancelled = true;
    };
  }, [admin, pathname]);

  useEffect(() => {
    for (const section of REMEMBERED_SECTIONS) rememberSectionLocation(sessionStorage, section, pathname + search);
  }, [pathname, search]);

  const linkTarget = (to: string) => (REMEMBERED_SECTIONS.has(to) ? sectionTarget(sessionStorage, to, pathname) : to);

  return (
    <div className="min-h-screen bg-paper text-ink">
      <div className={`grid min-h-screen lg:grid-cols-[260px_1fr] ${pathname.startsWith("/conversations") ? "lg:h-screen" : ""}`}>
        <aside className="flex flex-col bg-deep text-paper lg:overflow-y-auto">
          {/* Brand */}
          <div className="border-b border-white/10 px-6 py-7">
            <p className="font-display text-2xl leading-none">Dr. Jyotsna Jagtap</p>
            <p className="mt-2 text-sm text-paper/70">ENT Hospital &amp; Rhinoplasty Center</p>
          </div>

          {/* Primary nav */}
          <nav className="flex flex-1 flex-col gap-1 px-3 py-4">
            {visibleNav(admin, [{ to: "/", label: "Dashboard", icon: "home", permission: "dashboard.view" }]).map((item) => (
              <NavLink key={item.to} to="/" end className={({ isActive }) => navItem(isActive)}>
                <NavIcon name="home" /> Dashboard
              </NavLink>
            ))}

            {primaryLinks.map(({ to, label, icon, children }) => (
              <div key={to}>
                <NavLink
                  to={linkTarget(to)}
                  className={() => navItem(pathname === to || pathname.startsWith(`${to}/`))}
                >
                  <NavIcon name={icon} /> {label}
                  {to === "/conversations" && needsAttention > 0 && (
                    <span
                      className="ml-auto rounded-full bg-clay px-2 py-0.5 text-xs font-medium text-white"
                      aria-label={`${needsAttention} conversations need attention`}
                    >
                      {needsAttention}
                    </span>
                  )}
                </NavLink>
                {children?.map((child) => (
                  <NavLink
                    key={child.to}
                    to={child.to}
                    className={() =>
                      `ml-7 flex items-center rounded-lg px-3 py-1.5 text-sm ${linkFocus} ${
                        pathname === child.to || pathname.startsWith(`${child.to}/`)
                          ? "bg-white/20 font-medium text-white"
                          : "text-paper/70 hover:bg-white/10"
                      }`
                    }
                  >
                    {child.label}
                  </NavLink>
                ))}
              </div>
            ))}

            {settingsLinks.length > 0 && (
            <div className="mt-4 pt-4 border-t border-white/10">
              <button
                type="button"
                onClick={() => setSettingsOpen((v) => !v)}
                className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition-colors ${linkFocus} ${
                  inSettings ? "bg-white/10 font-medium text-white" : "text-paper/50 hover:bg-white/10 hover:text-paper/75"
                }`}
              >
                <NavIcon name="settings" />
                <span>Setup</span>
                <span className="ml-auto transition-transform duration-200" style={{ transform: settingsOpen ? "rotate(90deg)" : "rotate(0deg)" }}>
                  <NavIcon name="chevron" className="h-3.5 w-3.5" />
                </span>
              </button>
              {settingsOpen && (
                <div className="ml-3 mt-1 space-y-1 border-l border-white/10 pl-3">
                  {settingsLinks.map(({ to, label, icon }) => (
                    <NavLink
                      key={to}
                      to={to}
                      className={({ isActive }) =>
                        `flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm ${linkFocus} ${
                          isActive ? "bg-white/20 font-medium text-white" : "text-paper/60 hover:bg-white/10 hover:text-paper/80"
                        }`
                      }
                    >
                      <NavIcon name={icon} /> {label}
                    </NavLink>
                  ))}
                </div>
              )}
            </div>
            )}
          </nav>

          {/* User footer */}
          <div className="border-t border-white/10 px-5 py-4 text-sm">
            <p className="font-medium">{admin?.full_name ?? "Clinic staff"}</p>
            <p className="text-paper/60">{roleLabel(admin?.role)}</p>
            <button className="mt-3 text-paper/80 underline hover:text-white active:opacity-70" onClick={logout} type="button">
              Sign out
            </button>
          </div>
        </aside>

        <main className={pathname.startsWith("/conversations") ? "flex min-h-0 flex-col lg:h-screen lg:overflow-hidden" : "px-5 py-6 sm:px-8"}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}

export function LoadingBlock({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="px-5 py-6" role="status" aria-live="polite">
      <p className="text-sm text-ink/60">{label}</p>
      <div className="mt-3 space-y-2">
        <div className="h-3 w-2/3 animate-pulse rounded bg-stone-200" />
        <div className="h-3 w-1/2 animate-pulse rounded bg-stone-200" />
        <div className="h-3 w-3/5 animate-pulse rounded bg-stone-200" />
      </div>
    </div>
  );
}

export function LoadingRow({ cols, label = "Loading…" }: { cols: number; label?: string }) {
  return (
    <tr>
      <td className="px-4 py-6" colSpan={cols}>
        <div role="status" aria-live="polite">
          <p className="text-sm text-ink/60">{label}</p>
          <div className="mt-3 h-3 w-1/2 animate-pulse rounded bg-stone-200" />
        </div>
      </td>
    </tr>
  );
}

export function PageHeader({ title, action }: { title: string; action?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <h1 className="font-display text-4xl text-ink">{title}</h1>
      {action}
    </div>
  );
}

const STATUS_LABELS: Record<string, string> = {
  pending_human: "With the clinic",
  resolved: "Resolved",
  open: "Open",
};

export function StatusBadge({ value }: { value: string }) {
  const tone =
    value === "approved" || value === "read" || value === "sent" || value === "active" || value === "resolved"
      ? "bg-emerald-100 text-emerald-900"
      : value === "failed" || value === "rejected" || value === "opted_out"
        ? "bg-rose-100 text-rose-900"
        : value === "pending_human" || value === "scheduled" || value === "sending"
          ? "bg-amber-100 text-amber-950"
          : "bg-stone-200 text-stone-800";
  const label = STATUS_LABELS[value] ?? value.replaceAll("_", " ");
  return <span className={`rounded-full px-2.5 py-1 text-xs font-medium uppercase tracking-wide ${tone}`}>{label}</span>;
}

export function percent(value: number | null | undefined) {
  if (value === null || value === undefined) return "—";
  return `${Math.round(value * 100)}%`;
}

export function when(value: string | null | undefined) {
  if (!value) return "—";
  return new Date(value).toLocaleString();
}

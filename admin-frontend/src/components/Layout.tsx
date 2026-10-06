import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";

// Primary navigation — daily workflow items
const primaryLinks = [
  { to: "/patients", label: "Patients", icon: "👤" },
  { to: "/campaigns", label: "Campaigns", icon: "📣" },
  { to: "/conversations", label: "Conversations", icon: "💬" },
  { to: "/analytics", label: "Analytics", icon: "📊" },
];

// Settings nav — configuration / admin-only
const settingsLinks = [
  { to: "/content", label: "Media library", icon: "🖼️" },
  { to: "/templates", label: "WhatsApp templates", icon: "📝" },
  { to: "/faqs", label: "FAQ management", icon: "❓" },
];

export function Layout() {
  const { admin, logout } = useAuth();
  const [settingsOpen, setSettingsOpen] = useState(false);

  return (
    <div className="min-h-screen bg-paper text-ink">
      <div className="grid min-h-screen lg:grid-cols-[260px_1fr]">
        <aside className="flex flex-col bg-deep text-paper">
          {/* Brand */}
          <div className="border-b border-white/10 px-6 py-7">
            <p className="font-display text-2xl leading-none">Dr. Jyotsna Jagtap</p>
            <p className="mt-2 text-sm text-paper/70">ENT Hospital &amp; Rhinoplasty Center</p>
          </div>

          {/* Primary nav */}
          <nav className="flex flex-1 flex-col gap-1 px-3 py-4">
            <NavLink
              to="/"
              end
              className={({ isActive }) =>
                `flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm ${
                  isActive ? "bg-white/15 text-white" : "text-paper/75 hover:bg-white/10"
                }`
              }
            >
              <span>🏠</span> Dashboard
            </NavLink>

            {primaryLinks.map(({ to, label, icon }) => (
              <NavLink
                key={to}
                to={to}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm ${
                    isActive ? "bg-white/15 text-white" : "text-paper/75 hover:bg-white/10"
                  }`
                }
              >
                <span>{icon}</span> {label}
              </NavLink>
            ))}

            {/* Settings section */}
            <div className="mt-4 pt-4 border-t border-white/10">
              <button
                type="button"
                onClick={() => setSettingsOpen((v) => !v)}
                className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-paper/50 hover:text-paper/75 hover:bg-white/10 transition-colors"
              >
                <span>⚙️</span>
                <span>Campaign setup</span>
                <span className="ml-auto text-xs transition-transform duration-200" style={{ transform: settingsOpen ? "rotate(90deg)" : "rotate(0deg)" }}>
                  ›
                </span>
              </button>
              {settingsOpen && (
                <div className="ml-3 mt-1 space-y-1 border-l border-white/10 pl-3">
                  {settingsLinks.map(({ to, label, icon }) => (
                    <NavLink
                      key={to}
                      to={to}
                      className={({ isActive }) =>
                        `flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm ${
                          isActive ? "bg-white/15 text-white" : "text-paper/60 hover:bg-white/10 hover:text-paper/80"
                        }`
                      }
                    >
                      <span>{icon}</span> {label}
                    </NavLink>
                  ))}
                </div>
              )}
            </div>
          </nav>

          {/* User footer */}
          <div className="border-t border-white/10 px-5 py-4 text-sm">
            <p className="font-medium">{admin?.full_name ?? "Clinic staff"}</p>
            <p className="text-paper/60">{admin?.role ?? ""}</p>
            <button className="mt-3 text-paper/80 underline" onClick={logout} type="button">
              Sign out
            </button>
          </div>
        </aside>

        <main className="px-5 py-6 sm:px-8">
          <Outlet />
        </main>
      </div>
    </div>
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

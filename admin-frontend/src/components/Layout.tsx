import { NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";

const links = [
  ["/", "Dashboard"],
  ["/patients", "Patients"],
  ["/content", "Content"],
  ["/campaigns", "Campaigns"],
  ["/conversations", "Conversations"],
  ["/templates", "Templates"],
  ["/analytics", "Analytics"],
];

export function Layout() {
  const { admin, logout } = useAuth();
  return (
    <div className="min-h-screen bg-paper text-ink">
      <div className="grid min-h-screen lg:grid-cols-[250px_1fr]">
        <aside className="flex flex-col bg-deep text-paper">
          <div className="border-b border-white/10 px-6 py-7">
            <p className="font-display text-2xl leading-none">Dr. Jyotsna Jagtap</p>
            <p className="mt-2 text-sm text-paper/70">ENT Hospital & Rhinoplasty Center</p>
          </div>
          <nav className="flex flex-1 flex-col gap-1 px-3 py-4">
            {links.map(([to, label]) => (
              <NavLink
                key={to}
                to={to}
                end={to === "/"}
                className={({ isActive }) =>
                  `rounded-lg px-3 py-2 text-sm ${isActive ? "bg-white/15 text-white" : "text-paper/75 hover:bg-white/10"}`
                }
              >
                {label}
              </NavLink>
            ))}
          </nav>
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

export function StatusBadge({ value }: { value: string }) {
  const tone =
    value === "approved" || value === "read" || value === "sent" || value === "active" || value === "resolved"
      ? "bg-emerald-100 text-emerald-900"
      : value === "failed" || value === "rejected" || value === "opted_out"
        ? "bg-rose-100 text-rose-900"
        : value === "pending_human" || value === "scheduled" || value === "sending"
          ? "bg-amber-100 text-amber-950"
          : "bg-stone-200 text-stone-800";
  return <span className={`rounded-full px-2.5 py-1 text-xs font-medium uppercase tracking-wide ${tone}`}>{value.replaceAll("_", " ")}</span>;
}

export function percent(value: number | null | undefined) {
  if (value === null || value === undefined) return "—";
  return `${Math.round(value * 100)}%`;
}

export function when(value: string | null | undefined) {
  if (!value) return "—";
  return new Date(value).toLocaleString();
}

import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { AppointmentStatus } from "../components/AppointmentStatus";
import { AppointmentForm } from "../components/AppointmentForm";
import { LoadingRow, PageHeader } from "../components/Layout";
import { api, friendlyError } from "../services/api";
import {
  appointmentTypeLabel,
  formatVisitDate,
  formatVisitTime,
  type Appointment,
  type AppointmentView,
} from "../types";

const FILTERS: Array<[AppointmentView, string]> = [
  ["all", "All"],
  ["today", "Today"],
  ["upcoming", "Upcoming"],
  ["completed", "Completed"],
  ["cancelled", "Cancelled"],
];

const EMPTY: Record<AppointmentView, string> = {
  all: "No appointments yet. Use New appointment when a patient books a visit.",
  today: "No appointments today.",
  upcoming: "No upcoming appointments.",
  completed: "No completed appointments.",
  cancelled: "No cancelled appointments.",
};

export function AppointmentsPage() {
  const [items, setItems] = useState<Appointment[]>([]);
  const [filter, setFilter] = useState<AppointmentView>("upcoming");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [open, setOpen] = useState(false);
  const [reloadToken, setReloadToken] = useState(0);
  const requestId = useRef(0);

  useEffect(() => {
    const id = ++requestId.current;
    setLoading(true);
    setError("");
    api<{ items: Appointment[] }>(`/api/appointments?view=${filter}`)
      .then((result) => {
        if (id === requestId.current) setItems(result.items);
      })
      .catch((err: unknown) => {
        if (id === requestId.current) {
          setItems([]);
          setError(friendlyError(err, "Appointments could not be loaded. Try again."));
        }
      })
      .finally(() => {
        if (id === requestId.current) setLoading(false);
      });
  }, [filter, reloadToken]);

  function choose(value: AppointmentView) {
    if (value === filter) return;
    setFilter(value);
    setItems([]);
    setLoading(true);
    setError("");
    setNotice("");
  }

  return (
    <div>
      <PageHeader
        title="Appointments"
        action={
          <button
            className="primary"
            type="button"
            onClick={() => {
              setNotice("");
              setOpen(true);
            }}
          >
            + New appointment
          </button>
        }
      />
      {notice && (
        <p className="mb-4 rounded-xl bg-emerald-50 px-4 py-3 text-sm text-emerald-950" role="status">
          {notice}
        </p>
      )}
      {error && (
        <p className="mb-4 text-sm text-clay" role="alert">
          {error}{" "}
          <button className="underline" type="button" onClick={() => setReloadToken((value) => value + 1)}>
            Try again
          </button>
        </p>
      )}
      <div className="mb-5 flex flex-wrap gap-2">
        {FILTERS.map(([value, label]) => (
          <button
            key={value}
            type="button"
            aria-pressed={filter === value}
            onClick={() => choose(value)}
            className={`rounded-full border px-3 py-1.5 text-sm transition-colors ${
              filter === value ? "border-deep bg-deep text-white" : "border-line bg-white text-ink/80 hover:bg-paper"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      {loading && (
        <p className="mb-2 text-sm text-ink/60" role="status">
          Loading appointments…
        </p>
      )}
      <div className={`panel overflow-x-auto ${loading && items.length > 0 ? "opacity-70" : ""}`} aria-busy={loading}>
        <table className="w-full text-left text-sm">
          <thead className="text-ink/60">
            <tr>
              <th className="px-4 py-3">Patient</th>
              <th className="px-4 py-3">Appointment</th>
              <th className="px-4 py-3">Date</th>
              <th className="px-4 py-3">Time</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody>
            {loading && items.length === 0 && <LoadingRow cols={6} label="Loading appointments…" />}
            {items.map((item) => (
              <tr key={item.id} className="border-t border-line">
                <td className="px-4 py-3">{item.patient_name}</td>
                <td className="px-4 py-3">{appointmentTypeLabel(item.appointment_type)}</td>
                <td className="px-4 py-3 whitespace-nowrap">{formatVisitDate(item.start_time)}</td>
                <td className="px-4 py-3 whitespace-nowrap">{formatVisitTime(item.start_time)}</td>
                <td className="px-4 py-3">
                  <AppointmentStatus value={item.status} />
                </td>
                <td className="px-4 py-3">
                  <Link className="underline" to={`/appointments/${item.id}`}>
                    View
                  </Link>
                </td>
              </tr>
            ))}
            {!loading && !error && items.length === 0 && (
              <tr>
                <td className="px-4 py-6 text-ink/60" colSpan={6}>
                  {EMPTY[filter]}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {open && (
        <AppointmentForm
          mode="create"
          onClose={() => setOpen(false)}
          onSaved={() => {
            setOpen(false);
            setNotice("Appointment created.");
            setItems([]);
            setLoading(true);
            setFilter("upcoming");
            setReloadToken((value) => value + 1);
          }}
        />
      )}
    </div>
  );
}

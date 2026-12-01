import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { AppointmentCalendar } from "../components/AppointmentCalendar";
import { CancelledLabel, cancelledSurface, cancelledText } from "../components/CancelledAppointment";
import { AppointmentPanel } from "../components/AppointmentPanel";
import { AppointmentStatus } from "../components/AppointmentStatus";
import { AppointmentForm } from "../components/AppointmentForm";
import { ModalOverlay } from "../components/ModalOverlay";
import { LoadingRow, PageHeader } from "../components/Layout";
import { useAuth } from "../hooks/useAuth";
import { can } from "../lib/access";
import { sortVisitEntries, visitEntries } from "../lib/appointmentCalendarEntries";
import { appointmentEditNotice } from "../lib/appointmentStatus";
import { whatsappConfirmation, whatsappConfirmationSummary } from "../lib/appointmentWhatsApp";
import { shiftAnchor, visibleRange, type CalendarMode } from "../lib/calendarView";
import { typeSwatchClass } from "../lib/appointmentAppearance";
import { clinicIso, todayClinicDate, visitTimeError } from "../lib/clinicTime";
import { QuarterHourSelect } from "../components/QuarterHourSelect";
import type { ConsultationRequest } from "../lib/consultationRequest";
import { api, friendlyError } from "../services/api";
import {
  appointmentTypeLabel,
  formatVisitDate,
  formatVisitTime,
  type Appointment,
  type AppointmentTypeSetting,
  type AppointmentView,
  type ScheduleBlock,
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
  const { admin } = useAuth();
  const [params] = useSearchParams();
  const requestId = params.get("request");
  const [layout, setLayout] = useState<"calendar" | "list">("calendar");
  const [mode, setMode] = useState<CalendarMode>("week");
  const [anchor, setAnchor] = useState(todayClinicDate);
  const [items, setItems] = useState<Appointment[]>([]);
  const [blocks, setBlocks] = useState<ScheduleBlock[]>([]);
  const [settings, setSettings] = useState<AppointmentTypeSetting[]>([]);
  const [filter, setFilter] = useState<AppointmentView>("upcoming");
  const [hideCancelled, setHideCancelled] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [panelError, setPanelError] = useState("");
  const [open, setOpen] = useState(false);
  const [slot, setSlot] = useState<{ date: string; start: string; location?: string } | null>(null);
  const [blocking, setBlocking] = useState(false);
  const [selected, setSelected] = useState<Appointment | null>(null);
  const [editing, setEditing] = useState(false);
  const [pending, setPending] = useState<string | null>(null);
  const [requestPatient, setRequestPatient] = useState<{ id: string; name: string; phone_number: string } | undefined>();
  const [requestNotes, setRequestNotes] = useState("");
  const [requestType, setRequestType] = useState("");
  const [requestLink, setRequestLink] = useState<string | undefined>();
  const [reloadToken, setReloadToken] = useState(0);
  const requestSeq = useRef(0);

  const range = visibleRange(anchor, mode);
  const duration = settings.find((item) => item.appointment_type === "ent_consultation");
  const showCancelled = filter === "cancelled" || !hideCancelled;
  const listEntries = sortVisitEntries(
    visitEntries(items, showCancelled).filter((entry) => filter !== "cancelled" || entry.cancelled),
    filter === "completed" || filter === "cancelled" ? "desc" : "asc",
  );

  useEffect(() => {
    const id = ++requestSeq.current;
    setLoading(true);
    setError("");
    const path = layout === "list"
      ? `/api/appointments?view=${filter}`
      : `/api/appointments?range_start=${encodeURIComponent(range.start)}&range_end=${encodeURIComponent(range.end)}&limit=500`;
    const blocksPath = `/api/appointments/blocks?range_start=${encodeURIComponent(range.start)}&range_end=${encodeURIComponent(range.end)}`;
    Promise.all([
      api<{ items: Appointment[] }>(path),
      layout === "calendar" ? api<{ items: ScheduleBlock[] }>(blocksPath) : Promise.resolve({ items: [] as ScheduleBlock[] }),
      api<AppointmentTypeSetting[]>("/api/appointments/settings"),
    ])
      .then(([appointments, schedule, timing]) => {
        if (id !== requestSeq.current) return;
        setItems(appointments.items);
        setBlocks(schedule.items);
        setSettings(timing);
      })
      .catch((err: unknown) => {
        if (id !== requestSeq.current) return;
        setItems([]);
        setBlocks([]);
        setError(friendlyError(err, "Appointments could not be loaded. Try again."));
      })
      .finally(() => {
        if (id === requestSeq.current) setLoading(false);
      });
  }, [layout, filter, range.start, range.end, reloadToken]);

  useEffect(() => {
    if (!requestId) return;
    api<ConsultationRequest>(`/api/consultation-requests/${requestId}`)
      .then((request) => {
        if (request.appointment_id) {
          setNotice("This request is already linked to an appointment.");
          return;
        }
        if (!request.patient_id) {
          setError("Link a patient on the request before booking a visit.");
          return;
        }
        setRequestPatient({ id: request.patient_id, name: request.name, phone_number: request.phone_number });
        setRequestNotes(request.concern);
        setRequestType(request.service || "ent_consultation");
        setRequestLink(request.id);
        setOpen(true);
      })
      .catch((err: unknown) => setError(friendlyError(err, "That consultation request could not be loaded.")));
  }, [requestId]);

  function refresh() {
    setReloadToken((value) => value + 1);
  }

  function refreshAppointment(id: string) {
    api<Appointment>(`/api/appointments/${id}`)
      .then((updated) => {
        setSelected((current) => (current && current.id === id ? updated : current));
        setItems((current) => current.map((item) => (item.id === id ? updated : item)));
      })
      .catch(() => {});
  }

  function applySaved(updated: Appointment) {
    setSelected(updated);
    setItems((current) => current.map((item) => (item.id === updated.id ? updated : item)));
  }

  async function confirmVisit(appointment: Appointment) {
    setPending("confirm");
    setPanelError("");
    setNotice("");
    try {
      const updated = await api<Appointment>(`/api/appointments/${appointment.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: "confirmed" }),
      });
      applySaved(updated);
      setNotice("Appointment confirmed.");
      refresh();
    } catch (err) {
      setPanelError(friendlyError(err, "The appointment could not be confirmed. Please try again."));
    } finally {
      setPending(null);
    }
  }

  async function markCompleted(appointment: Appointment) {
    setPending("complete");
    setPanelError("");
    try {
      const updated = await api<Appointment>(`/api/appointments/${appointment.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: "completed" }),
      });
      applySaved(updated);
      setNotice("Marked as completed.");
      refresh();
    } catch (err) {
      setPanelError(friendlyError(err, "The appointment could not be updated. Please try again."));
    } finally {
      setPending(null);
    }
  }

  async function cancelVisit(appointment: Appointment) {
    setPending("cancel");
    setPanelError("");
    try {
      const updated = await api<Appointment>(`/api/appointments/${appointment.id}/cancel`, { method: "POST" });
      applySaved(updated);
      setNotice("Appointment cancelled. That time is free to book again.");
      refresh();
    } catch (err) {
      setPanelError(friendlyError(err, "The appointment could not be cancelled. Please try again."));
    } finally {
      setPending(null);
    }
  }

  async function removeBlock(block: ScheduleBlock) {
    setError("");
    try {
      await api(`/api/appointments/blocks/${block.id}`, { method: "DELETE" });
      setNotice(block.kind === "closure" ? "Clinic closure removed." : "Unavailable time removed.");
      refresh();
    } catch (err) {
      setError(friendlyError(err, "That time block could not be removed."));
    }
  }

  return (
    <div>
      <PageHeader
        title="Appointments"
        action={
          <div className="flex flex-wrap gap-2">
            {can(admin, "consultations.view") && <Link className="secondary" to="/appointments/requests">Consultation requests</Link>}
            {can(admin, "feedback.view") && <Link className="secondary" to="/appointments/feedback">Feedback</Link>}
            {can(admin, "settings.access") && (
              <button className="secondary" type="button" onClick={() => { setNotice(""); setBlocking(true); }}>Block time</button>
            )}
            {can(admin, "appointments.create") && (
              <button className="primary" type="button" onClick={() => { setNotice(""); setRequestPatient(undefined); setRequestLink(undefined); setRequestNotes(""); setRequestType(""); setSlot(null); setOpen(true); }}>
                + New appointment
              </button>
            )}
          </div>
        }
      />
      {notice && <p className="mb-4 rounded-xl bg-emerald-50 px-4 py-3 text-sm text-emerald-950" role="status">{notice}</p>}
      {error && (
        <p className="mb-4 text-sm text-clay" role="alert">
          {error}{" "}
          <button className="underline" type="button" onClick={refresh}>Try again</button>
        </p>
      )}
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <button type="button" className={layout === "calendar" ? "primary" : "secondary"} aria-pressed={layout === "calendar"} onClick={() => setLayout("calendar")}>Calendar</button>
        <button type="button" className={layout === "list" ? "primary" : "secondary"} aria-pressed={layout === "list"} onClick={() => setLayout("list")}>List</button>
        <label className="inline-flex items-center gap-2 rounded-full border border-line bg-white px-3 py-1.5 text-sm text-ink/80">
          <input
            type="checkbox"
            checked={hideCancelled}
            disabled={layout === "list" && filter === "cancelled"}
            onChange={(event) => setHideCancelled(event.target.checked)}
          />
          Hide cancelled
        </label>
      </div>
      {layout === "list" && (
        <div className="mb-5 flex flex-wrap gap-2">
          {FILTERS.map(([value, label]) => (
            <button
              key={value}
              type="button"
              aria-pressed={filter === value}
              onClick={() => { setFilter(value); setItems([]); setLoading(true); setError(""); setNotice(""); }}
              className={`rounded-full border px-3 py-1.5 text-sm ${filter === value ? "border-deep bg-deep text-white" : "border-line bg-white text-ink/80"}`}
            >
              {label}
            </button>
          ))}
        </div>
      )}
      {loading && <p className="mb-2 text-sm text-ink/60" role="status">Loading appointments…</p>}
      {layout === "calendar" ? (
        <AppointmentCalendar
          mode={mode}
          anchor={anchor}
          appointments={items}
          blocks={blocks}
          onMode={setMode}
          onAnchor={(direction) => setAnchor((current) => shiftAnchor(current, mode, direction))}
          onToday={() => setAnchor(todayClinicDate())}
          onOpenDay={(day) => { setMode("day"); setAnchor(day); }}
          onSelect={(appointment) => { setSelected(appointment); setPanelError(""); void refreshAppointment(appointment.id); }}
          onSelectTime={can(admin, "appointments.create") ? (day, time, location) => {
            setNotice("");
            setEditing(false);
            setRequestPatient(undefined);
            setRequestLink(undefined);
            setRequestNotes("");
            setRequestType("");
            setSlot({ date: day, start: time, location });
            setOpen(true);
          } : undefined}
          onRemoveBlock={can(admin, "settings.access") ? removeBlock : undefined}
          hideCancelled={hideCancelled}
        />
      ) : (
        <div className={`panel overflow-x-auto ${loading && items.length > 0 ? "opacity-70" : ""}`} aria-busy={loading}>
          <table className="w-full text-left text-sm">
            <thead className="text-ink/60">
              <tr>
                <th className="px-4 py-3">Patient</th>
                <th className="px-4 py-3">Appointment</th>
                <th className="px-4 py-3">Date</th>
                <th className="px-4 py-3">Time</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">WhatsApp</th>
                <th className="px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody>
              {loading && items.length === 0 && <LoadingRow cols={7} label="Loading appointments…" />}
              {listEntries.map((entry) => {
                const item = entry.appointment;
                return (
                  <tr key={entry.key} className={`border-t border-line ${entry.cancelled ? cancelledSurface : ""}`}>
                    <td className={`px-4 py-3 ${entry.cancelled ? cancelledText : ""}`}>{item.patient_name}</td>
                    <td className="px-4 py-3">
                      <span className={`inline-flex items-center gap-2 ${entry.cancelled ? cancelledText : ""}`}>
                        <span className={`inline-block h-2.5 w-2.5 rounded-sm border ${typeSwatchClass(item.appointment_type, entry.cancelled)}`} />
                        {appointmentTypeLabel(item.appointment_type, item.custom_type_name)}
                      </span>
                    </td>
                    <td className={`px-4 py-3 whitespace-nowrap ${entry.cancelled ? cancelledText : ""}`}>{formatVisitDate(entry.startTime)}</td>
                    <td className={`px-4 py-3 whitespace-nowrap ${entry.cancelled ? cancelledText : ""}`}>{formatVisitTime(entry.startTime)}</td>
                    <td className="px-4 py-3">
                      {entry.formerSlot ? (
                        <span className="text-[10px] font-semibold uppercase tracking-wider text-ink/50">Former time</span>
                      ) : entry.cancelled ? (
                        <CancelledLabel />
                      ) : (
                        <AppointmentStatus value={item.status} />
                      )}
                    </td>
                    <td className="px-4 py-3">{whatsappConfirmationSummary(whatsappConfirmation(item))}</td>
                    <td className="px-4 py-3">
                      <button type="button" className="underline" onClick={() => { setSelected(item); setPanelError(""); void refreshAppointment(item.id); }}>View</button>
                    </td>
                  </tr>
                );
              })}
              {!loading && !error && listEntries.length === 0 && (
                <tr>
                  <td className="px-4 py-6 text-ink/60" colSpan={7}>
                    {items.length > 0 && hideCancelled && filter !== "cancelled"
                      ? "Cancelled appointments are hidden."
                      : EMPTY[filter]}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}
      {selected && !editing && (
        <AppointmentPanel
          appointment={selected}
          error={panelError}
          pending={pending}
          onClose={() => setSelected(null)}
          onConfirm={() => confirmVisit(selected)}
          onReschedule={() => setEditing(true)}
          onComplete={() => markCompleted(selected)}
          onCancel={() => cancelVisit(selected)}
          allowConfirm={can(admin, "appointments.confirm")}
          allowEdit={can(admin, "appointments.edit")}
          allowCancel={can(admin, "appointments.cancel")}
        />
      )}
      {(open || editing) && (
        <AppointmentForm
          mode={editing ? "edit" : "create"}
          initial={editing ? selected ?? undefined : undefined}
          lockedPatient={editing ? undefined : requestPatient}
          initialNotes={editing ? "" : requestNotes}
          initialType={editing ? "" : requestType}
          initialDate={editing ? "" : slot?.date || ""}
          initialStart={editing ? "" : slot?.start || ""}
          initialLocation={editing ? "" : slot?.location || ""}
          typeSettings={settings}
          durationMinutes={duration?.duration_minutes ?? 30}
          consultationRequestId={editing ? undefined : requestLink}
          onClose={() => { setOpen(false); setEditing(false); setSlot(null); }}
          onSaved={(saved) => {
            const before = selected;
            const confirmation = whatsappConfirmation(saved);
            const created = !editing;
            const failed = created && confirmation?.status === "Failed";
            const summary = whatsappConfirmationSummary(confirmation);
            const notice = editing && before
              ? appointmentEditNotice(before, saved)
              : `Appointment created. WhatsApp confirmation: ${summary}.`;
            setOpen(false);
            setEditing(false);
            setSlot(null);
            setSelected(saved);
            setItems((current) => current.map((item) => (item.id === saved.id ? saved : item)));
            setNotice(failed ? "Appointment created. It stays on the calendar." : notice);
            setError(failed ? `WhatsApp confirmation was not sent. ${confirmation?.error_message || "Check the appointment for the reason."}` : "");
            setPanelError("");
            refresh();
          }}
        />
      )}
      {blocking && (
        <BlockTimeForm
          onClose={() => setBlocking(false)}
          onSaved={() => { setBlocking(false); setNotice("Unavailable time saved."); refresh(); }}
        />
      )}
    </div>
  );
}

function BlockTimeForm({ onClose, onSaved }: { onClose: () => void; onSaved: () => void }) {
  const [kind, setKind] = useState<"unavailable" | "closure">("unavailable");
  const [date, setDate] = useState(todayClinicDate());
  const [start, setStart] = useState("13:00");
  const [end, setEnd] = useState("14:00");
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    const startIso = clinicIso(date, kind === "closure" ? "00:00" : start);
    const endIso = kind === "closure" ? clinicIso(shiftAnchor(date, "day", 1), "00:00") : clinicIso(date, end);
    const order = visitTimeError(startIso, endIso);
    if (order) {
      setError(order);
      return;
    }
    setSaving(true);
    setError("");
    try {
      await api("/api/appointments/blocks", {
        method: "POST",
        body: JSON.stringify({ kind, start_time: startIso, end_time: endIso, reason }),
      });
      onSaved();
    } catch (err) {
      setError(friendlyError(err, "That time could not be blocked."));
      setSaving(false);
    }
  }

  return (
    <ModalOverlay labelledBy="block-time-title">
      <form className="panel relative z-10 w-full max-w-md space-y-3 p-6" onSubmit={onSubmit}>
        <h2 id="block-time-title" className="font-display text-3xl">Block time</h2>
        <label className="block text-sm text-ink/70" htmlFor="block-kind">Type</label>
        <select id="block-kind" value={kind} onChange={(event) => setKind(event.target.value as "unavailable" | "closure")}>
          <option value="unavailable">Unavailable</option>
          <option value="closure">Clinic closure</option>
        </select>
        <label className="block text-sm text-ink/70" htmlFor="block-date">Date</label>
        <input id="block-date" type="date" value={date} onChange={(event) => setDate(event.target.value)} required />
        {kind === "unavailable" && (
          <div className="grid grid-cols-2 gap-2">
            <QuarterHourSelect id="block-start" label="Start" value={start} onChange={setStart} />
            <QuarterHourSelect id="block-end" label="End" value={end} onChange={setEnd} />
          </div>
        )}
        <input aria-label="Reason" placeholder="Reason" value={reason} onChange={(event) => setReason(event.target.value)} />
        {error && <p className="text-sm text-clay" role="alert">{error}</p>}
        <div className="flex gap-2">
          <button className="primary" type="submit" disabled={saving}>{saving ? "Saving…" : "Save block"}</button>
          <button className="secondary" type="button" onClick={onClose}>Close</button>
        </div>
      </form>
    </ModalOverlay>
  );
}

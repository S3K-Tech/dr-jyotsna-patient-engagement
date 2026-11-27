import { blockCoversDay, onClinicDay, periodLabel, type CalendarMode, visibleDays } from "../lib/calendarView";
import { formatClinicDay } from "../lib/clinicTime";
import { appointmentTypeLabel, formatVisitTime, type Appointment, type ScheduleBlock } from "../types";

const MODES: Array<[CalendarMode, string]> = [
  ["day", "Day"],
  ["week", "Week"],
  ["month", "Month"],
];

export function AppointmentCalendar({
  mode,
  anchor,
  appointments,
  blocks,
  onMode,
  onAnchor,
  onToday,
  onSelect,
  onRemoveBlock,
}: {
  mode: CalendarMode;
  anchor: string;
  appointments: Appointment[];
  blocks: ScheduleBlock[];
  onMode: (mode: CalendarMode) => void;
  onAnchor: (direction: -1 | 1) => void;
  onToday: () => void;
  onSelect: (appointment: Appointment) => void;
  onRemoveBlock?: (block: ScheduleBlock) => void;
}) {
  const days = visibleDays(anchor, mode);
  const month = anchor.slice(0, 7);
  return (
    <section className="panel p-4" aria-label="Appointment calendar">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="secondary" onClick={() => onAnchor(-1)} aria-label="Previous">
            Previous
          </button>
          <button type="button" className="secondary" onClick={onToday}>
            Today
          </button>
          <button type="button" className="secondary" onClick={() => onAnchor(1)} aria-label="Next">
            Next
          </button>
          <h2 className="px-1 text-sm font-medium">{periodLabel(anchor, mode)}</h2>
        </div>
        <div className="flex gap-2">
          {MODES.map(([value, label]) => (
            <button
              key={value}
              type="button"
              aria-pressed={mode === value}
              className={mode === value ? "primary" : "secondary"}
              onClick={() => onMode(value)}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      <p className="mb-3 text-xs text-ink/60">Times are India time (Asia/Kolkata). A visit also holds its rest buffer.</p>
      {mode === "month" ? (
        <div className="grid grid-cols-7 gap-1 text-xs">
          {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((label) => (
            <div key={label} className="px-1 py-1 text-ink/50">{label}</div>
          ))}
          {days.map((day) => {
            const inMonth = day.startsWith(month);
            const visits = onClinicDay(appointments, day);
            const closed = blocks.filter((block) => blockCoversDay(block, day));
            return (
              <div key={day} className={`min-h-24 rounded-lg border border-line p-1 ${inMonth ? "bg-white" : "bg-paper text-ink/40"}`}>
                <div className="mb-1 font-medium">{Number(day.slice(8))}</div>
                {closed.slice(0, 1).map((block) => (
                  <p key={block.id} className="truncate text-clay">{block.kind === "closure" ? "Closed" : "Unavailable"}</p>
                ))}
                {visits.slice(0, 2).map((visit) => (
                  <button key={visit.id} type="button" className="block w-full truncate text-left hover:underline" onClick={() => onSelect(visit)}>
                    {formatVisitTime(visit.start_time)} {visit.patient_name}
                  </button>
                ))}
                {visits.length > 2 && <p className="text-ink/50">+{visits.length - 2} more</p>}
              </div>
            );
          })}
        </div>
      ) : (
        <div className={`grid gap-2 ${mode === "week" ? "grid-cols-7" : "grid-cols-1"}`}>
          {days.map((day) => {
            const visits = onClinicDay(appointments, day);
            const closed = blocks.filter((block) => blockCoversDay(block, day));
            return (
              <div key={day} className="min-h-48 rounded-xl border border-line bg-white p-2">
                <h3 className="mb-2 text-xs font-medium text-ink/70">{formatClinicDay(day)}</h3>
                <div className="space-y-1.5">
                  {closed.map((block) => (
                    <div key={block.id} className="rounded-lg bg-paper px-2 py-1 text-xs text-ink/70">
                      <p className="font-medium">{block.kind === "closure" ? "Closed" : "Unavailable"}</p>
                      <p>{formatVisitTime(block.start_time)}–{formatVisitTime(block.end_time)}</p>
                      {block.reason && <p className="truncate">{block.reason}</p>}
                      {onRemoveBlock && <button type="button" className="underline" onClick={() => onRemoveBlock(block)}>Remove</button>}
                    </div>
                  ))}
                  {visits.map((visit) => (
                    <button
                      key={visit.id}
                      type="button"
                      className="block w-full rounded-lg border border-line px-2 py-1.5 text-left text-xs hover:bg-paper"
                      onClick={() => onSelect(visit)}
                    >
                      <span className="block font-medium">{visit.patient_name}</span>
                      <span className="block text-ink/70">{formatVisitTime(visit.start_time)}</span>
                      <span className="block truncate text-ink/60">{appointmentTypeLabel(visit.appointment_type)}</span>
                      <span className="block capitalize text-ink/60">{visit.status.replace("_", " ")}</span>
                    </button>
                  ))}
                  {visits.length === 0 && closed.length === 0 && <p className="text-xs text-ink/40">No visits</p>}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}

import { entriesOnDay, visitEntries, type VisitEntry } from "../lib/appointmentCalendarEntries";
import {
  CALENDAR_LEGEND,
  SWATCH_CLASS,
  visitSurface,
} from "../lib/appointmentAppearance";
import {
  HOUR_HEIGHT,
  blockBox,
  entrySpan,
  eventBox,
  gridWindow,
  hourMarks,
  placeEntries,
  slotMarks,
} from "../lib/appointmentCalendarLayout";
import { blockCoversDay, periodLabel, type CalendarMode, visibleDays } from "../lib/calendarView";
import { formatClinicDay } from "../lib/clinicTime";
import { hourAxisLabel, formatQuarterLabel } from "../lib/appointmentTime";
import { appointmentTypeLabel, formatVisitTime, type Appointment, type ScheduleBlock } from "../types";
import { CancelledLabel, cancelledText } from "./CancelledAppointment";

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
  onSelectTime,
  hideCancelled = false,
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
  onSelectTime?: (day: string, time: string) => void;
  hideCancelled?: boolean;
}) {
  const days = visibleDays(anchor, mode);
  const month = anchor.slice(0, 7);
  const entries = visitEntries(appointments, !hideCancelled);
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
      <CalendarLegend />
      {mode === "month" ? (
        <div className="grid grid-cols-7 gap-1 text-xs">
          {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((label) => (
            <div key={label} className="px-1 py-1 text-ink/50">{label}</div>
          ))}
          {days.map((day) => {
            const inMonth = day.startsWith(month);
            const visits = entriesOnDay(entries, day);
            const closed = blocks.filter((block) => blockCoversDay(block, day));
            return (
              <div key={day} className={`min-h-24 rounded-lg border border-line p-1 ${inMonth ? "bg-white" : "bg-paper text-ink/40"}`}>
                <div className="mb-1 font-medium">{Number(day.slice(8))}</div>
                {closed.slice(0, 1).map((block) => (
                  <p key={block.id} className="truncate text-clay">{block.kind === "closure" ? "Closed" : "Unavailable"}</p>
                ))}
                {visits.slice(0, 2).map((visit) => {
                  const label = appointmentTypeLabel(visit.appointment.appointment_type, visit.appointment.custom_type_name);
                  return (
                  <button
                    key={visit.key}
                    type="button"
                    data-tone={visit.cancelled ? "cancelled" : undefined}
                    className={`mb-0.5 block w-full rounded border px-1 py-0.5 text-left ${visitSurface(visit.appointment.appointment_type, visit.appointment.status, visit.cancelled)}`}
                    aria-label={visitLabel(visit)}
                    onClick={() => onSelect(visit.appointment)}
                  >
                    {visit.cancelled ? (
                      <>
                        <span className={`block truncate ${cancelledText}`}>
                          {formatVisitTime(visit.startTime)} {visit.appointment.patient_name}
                        </span>
                        <span className={`block truncate ${cancelledText}`}>{label}</span>
                        {visit.formerSlot ? (
                          <span className="text-[9px] font-semibold uppercase tracking-wider text-ink/50">Former time</span>
                        ) : (
                          <CancelledLabel compact />
                        )}
                      </>
                    ) : (
                      <span className="block truncate">
                        {formatVisitTime(visit.startTime)} {visit.appointment.patient_name} · {label}
                      </span>
                    )}
                  </button>
                  );
                })}
                {visits.length > 2 && <p className="text-ink/50">+{visits.length - 2} more</p>}
              </div>
            );
          })}
        </div>
      ) : (
        <TimeGrid
          days={days}
          entries={entries}
          blocks={blocks}
          onSelect={onSelect}
          onRemoveBlock={onRemoveBlock}
          onSelectTime={onSelectTime}
        />
      )}
    </section>
  );
}

function CalendarLegend() {
  return (
    <ul className="mb-3 flex flex-wrap gap-x-3 gap-y-1 text-xs text-ink/70" aria-label="Appointment colours">
      {CALENDAR_LEGEND.map((item) => (
        <li key={item.tone} className="inline-flex items-center gap-1.5">
          <span className={`inline-block h-2.5 w-2.5 rounded-sm border ${SWATCH_CLASS[item.tone]}`} />
          {item.label}
        </li>
      ))}
    </ul>
  );
}

function TimeGrid({
  days,
  entries,
  blocks,
  onSelect,
  onRemoveBlock,
  onSelectTime,
}: {
  days: string[];
  entries: VisitEntry[];
  blocks: ScheduleBlock[];
  onSelect: (appointment: Appointment) => void;
  onRemoveBlock?: (block: ScheduleBlock) => void;
  onSelectTime?: (day: string, time: string) => void;
}) {
  const visible = days.flatMap((day) => entriesOnDay(entries, day));
  const window = gridWindow(visible.map(entrySpan));
  const hours = hourMarks(window.start, window.end);
  const slots = slotMarks(window.start, window.end);
  const height = ((window.end - window.start) / 60) * HOUR_HEIGHT;
  return (
    <div className="isolate max-h-[42rem] overflow-auto">
      <div
        className="grid min-w-[18rem]"
        style={{ gridTemplateColumns: `3.25rem repeat(${days.length}, minmax(7.5rem, 1fr))` }}
      >
        <div className="sticky top-0 z-20 bg-white" />
        {days.map((day) => (
          <h3 key={day} className="sticky top-0 z-20 border-b border-line bg-white px-1 py-2 text-xs font-medium text-ink/70">
            {formatClinicDay(day)}
          </h3>
        ))}
        <div className="sticky left-0 z-10 border-r border-line bg-white" style={{ height }}>
          {hours.map((hour) => (
            <div
              key={hour}
              className="absolute right-1 text-[11px] font-medium text-ink/70"
              style={{ top: ((hour * 60 - window.start) / 60) * HOUR_HEIGHT + 2 }}
            >
              {hourAxisLabel(hour)}
            </div>
          ))}
        </div>
        {days.map((day) => {
          const visits = placeEntries(entriesOnDay(entries, day));
          const closed = blocks.filter((block) => blockCoversDay(block, day));
          return (
            <div key={day} className="relative border-l border-line" style={{ height }}>
              {slots.map((time, index) => (
                <div
                  key={time}
                  className={`pointer-events-none absolute inset-x-0 border-t ${index % 4 === 0 ? "border-ink/15" : "border-ink/[0.06]"}`}
                  style={{ top: (index * HOUR_HEIGHT) / 4 }}
                />
              ))}
              {onSelectTime &&
                slots.map((time, index) => (
                  <button
                    key={time}
                    type="button"
                    className="absolute inset-x-0 z-[1] hover:bg-ink/[0.03]"
                    style={{ top: (index * HOUR_HEIGHT) / 4, height: HOUR_HEIGHT / 4 }}
                    aria-label={`${formatQuarterLabel(time)} ${formatClinicDay(day)}`}
                    onClick={() => onSelectTime(day, time)}
                  />
                ))}
              {closed.map((block) => {
                const box = blockBox(day, block, window.start, window.end);
                if (!box) return null;
                return (
                  <div
                    key={block.id}
                    className="absolute inset-x-1 z-[2] overflow-hidden rounded-md bg-paper/90 px-1 py-1 text-xs text-ink/70"
                    style={{ top: box.top, height: box.height }}
                  >
                    <p className="font-medium">{block.kind === "closure" ? "Closed" : "Unavailable"}</p>
                    <p>{formatVisitTime(block.start_time)}–{formatVisitTime(block.end_time)}</p>
                    {block.reason && <p className="truncate">{block.reason}</p>}
                    {onRemoveBlock && (
                      <button type="button" className="underline" onClick={() => onRemoveBlock(block)}>
                        Remove
                      </button>
                    )}
                  </div>
                );
              })}
              {visits.map(({ entry, column, columnCount, span }) => {
                const box = eventBox(span, window.start);
                const label = appointmentTypeLabel(entry.appointment.appointment_type, entry.appointment.custom_type_name);
                const when = entry.formerSlot
                  ? formatVisitTime(entry.startTime)
                  : `${formatVisitTime(entry.startTime)}–${formatVisitTime(entry.appointment.end_time)}`;
                const compact = box.height < 44;
                return (
                  <button
                    key={entry.key}
                    type="button"
                    data-tone={entry.cancelled ? "cancelled" : undefined}
                    aria-label={visitLabel(entry)}
                    className={`absolute z-[3] overflow-hidden rounded-md border text-left text-xs leading-tight ${compact ? "px-1 py-0.5" : "px-1.5 py-1"} ${visitSurface(entry.appointment.appointment_type, entry.appointment.status, entry.cancelled)}`}
                    style={{
                      top: box.top,
                      height: box.height,
                      left: `calc(${(column / columnCount) * 100}% + 2px)`,
                      width: `calc(${100 / columnCount}% - 4px)`,
                    }}
                    onClick={() => onSelect(entry.appointment)}
                  >
                    {compact ? (
                      <span className={`block truncate font-medium ${entry.cancelled ? cancelledText : ""}`}>
                        {entry.formerSlot ? "Former time · " : entry.cancelled ? "Cancelled · " : ""}{entry.appointment.patient_name} · {when} · {label}
                      </span>
                    ) : (
                      <>
                        {entry.formerSlot ? (
                          <span className="block text-[9px] font-semibold uppercase tracking-wider text-ink/50">Former time</span>
                        ) : entry.cancelled ? (
                          <CancelledLabel compact />
                        ) : null}
                        <span className={`block truncate font-medium ${entry.cancelled ? cancelledText : ""}`}>{entry.appointment.patient_name}</span>
                        <span className={`block truncate ${entry.cancelled ? cancelledText : "text-ink/70"}`}>
                          {box.height >= 80 ? when : `${when} · ${label}`}
                        </span>
                        {box.height >= 80 && (
                          <span className={`block truncate ${entry.cancelled ? cancelledText : "text-ink/60"}`}>{label}</span>
                        )}
                        {box.height >= 80 && !entry.cancelled && (
                          <span className="block capitalize text-ink/60">{entry.appointment.status.replace("_", " ")}</span>
                        )}
                      </>
                    )}
                  </button>
                );
              })}
              {visits.length === 0 && closed.length === 0 && <p className="sr-only">No visits</p>}
            </div>
          );
        })}
      </div>
    </div>
  );
}

function visitLabel(visit: VisitEntry) {
  const name = visit.appointment.patient_name;
  const when = formatVisitTime(visit.startTime);
  const kind = appointmentTypeLabel(visit.appointment.appointment_type, visit.appointment.custom_type_name);
  if (visit.formerSlot) return `${name}, cancelled former time, ${when}. Opens the rescheduled appointment.`;
  if (visit.cancelled) return `${name}, cancelled, ${when}`;
  return `${name}, ${kind}, ${visit.appointment.status.replace("_", " ")}, ${when}`;
}

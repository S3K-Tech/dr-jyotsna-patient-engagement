import { useEffect, useRef } from "react";
import { entriesOnDay, visitEntries, type VisitEntry } from "../lib/appointmentCalendarEntries";
import {
  CALENDAR_LEGEND,
  SWATCH_CLASS,
  visitAccent,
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
  scrollFocusMinute,
  slotMarks,
} from "../lib/appointmentCalendarLayout";
import {
  blockCoversDay,
  clinicWeekday,
  dayHeading,
  periodLabel,
  type CalendarMode,
  visibleDays,
} from "../lib/calendarView";
import { clinicTimeInput, formatClinicDay, todayClinicDate } from "../lib/clinicTime";
import { hourAxisLabel, formatQuarterLabel } from "../lib/appointmentTime";
import { cardNotes } from "../lib/appointmentCardNotes";
import { bookableGridSlots } from "../lib/clinicSchedule";
import {
  CLINIC_LOCATIONS,
  appointmentClinicLane,
  locationLaneBox,
  type ClinicLocationId,
} from "../lib/clinicLocations";
import { appointmentTypeLabel, formatVisitTime, type Appointment, type ScheduleBlock } from "../types";
import { CancelledLabel, cancelledText } from "./CancelledAppointment";

const MODES: Array<[CalendarMode, string]> = [
  ["day", "Day"],
  ["week", "Week"],
  ["month", "Month"],
];

const STEP: Record<CalendarMode, string> = {
  day: "day",
  week: "week",
  month: "month",
};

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
  onOpenDay,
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
  onSelectTime?: (day: string, time: string, location: ClinicLocationId) => void;
  onOpenDay?: (day: string) => void;
  hideCancelled?: boolean;
}) {
  const days = visibleDays(anchor, mode);
  const month = anchor.slice(0, 7);
  const entries = visitEntries(appointments, !hideCancelled);
  const step = STEP[mode];
  const today = todayClinicDate();
  return (
    <section className="panel min-w-0 overflow-hidden p-3 sm:p-4" aria-label="Appointment calendar">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <div className="inline-flex items-center rounded-full border border-line bg-paper/60 p-0.5">
            <button type="button" className="rounded-full px-3 py-1.5 text-sm text-ink hover:bg-white" onClick={() => onAnchor(-1)} aria-label={`Previous ${step}`}>
              Previous {step}
            </button>
            <button type="button" className="rounded-full px-3 py-1.5 text-sm font-medium text-tide hover:bg-white" onClick={onToday}>
              Today
            </button>
            <button type="button" className="rounded-full px-3 py-1.5 text-sm text-ink hover:bg-white" onClick={() => onAnchor(1)} aria-label={`Next ${step}`}>
              Next {step}
            </button>
          </div>
          <h2 className="min-w-0 px-1 text-base font-medium tracking-tight text-ink">{periodLabel(anchor, mode)}</h2>
        </div>
        <div className="inline-flex rounded-full border border-line bg-paper/60 p-0.5" role="group" aria-label="Calendar view">
          {MODES.map(([value, label]) => (
            <button
              key={value}
              type="button"
              aria-pressed={mode === value}
              className={`rounded-full px-3 py-1.5 text-sm ${mode === value ? "bg-white font-medium text-deep shadow-sm" : "text-ink/70 hover:text-ink"}`}
              onClick={() => onMode(value)}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      <p className="mb-2 text-xs text-ink/60">Times are India time (Asia/Kolkata). Scroll sideways for Saturday and Sunday.</p>
      <CalendarLegend />
      {mode === "month" ? (
        <div className="grid grid-cols-7 gap-1 text-xs">
          {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((label) => (
            <div key={label} className="px-1 py-1 text-[11px] font-medium uppercase tracking-wide text-ink/45">{label}</div>
          ))}
          {days.map((day) => {
            const inMonth = day.startsWith(month);
            const visits = entriesOnDay(entries, day);
            const closed = blocks.filter((block) => blockCoversDay(block, day));
            const isToday = day === today;
            const weekend = clinicWeekday(day) === 0 || clinicWeekday(day) === 6;
            return (
              <div key={day} className={`min-h-24 rounded-xl border border-line/80 p-1 ${inMonth ? (weekend ? "bg-paper/50" : "bg-white") : "bg-paper/80 text-ink/40"}`}>
                <button
                  type="button"
                  className={`mb-1 inline-flex h-6 min-w-6 items-center justify-center rounded-full px-1 text-xs font-medium ${isToday ? "bg-tide text-white" : "text-ink hover:bg-paper"}`}
                  aria-label={`Open ${formatClinicDay(day)}`}
                  onClick={() => onOpenDay?.(day)}
                >
                  {Number(day.slice(8))}
                </button>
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
                    className={`relative mb-0.5 block w-full overflow-hidden rounded-md border px-1.5 py-0.5 pl-2 text-left ${visitSurface(visit.appointment.appointment_type, visit.appointment.status, visit.cancelled)}`}
                    aria-label={visitLabel(visit)}
                    onClick={() => onSelect(visit.appointment)}
                  >
                    <span className={`absolute bottom-1 left-0.5 top-1 w-0.5 rounded-full ${visitAccent(visit.appointment.appointment_type, visit.cancelled)}`} aria-hidden />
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
                      <>
                        <span className="block truncate">
                          {formatVisitTime(visit.startTime)} {visit.appointment.patient_name} · {label}
                        </span>
                        {cardNotes(visit.appointment, false) && (
                          <span className="mt-0.5 line-clamp-2 text-[10px] leading-snug text-ink/60">{cardNotes(visit.appointment, false)}</span>
                        )}
                      </>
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
          today={today}
          onSelect={onSelect}
          onRemoveBlock={onRemoveBlock}
          onSelectTime={onSelectTime}
          onOpenDay={onOpenDay}
        />
      )}
    </section>
  );
}

function CalendarLegend() {
  return (
    <ul className="mb-2 flex flex-wrap gap-x-3 gap-y-1 text-xs text-ink/70" aria-label="Appointment colours">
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
  today,
  onSelect,
  onRemoveBlock,
  onSelectTime,
  onOpenDay,
}: {
  days: string[];
  entries: VisitEntry[];
  blocks: ScheduleBlock[];
  today: string;
  onSelect: (appointment: Appointment) => void;
  onRemoveBlock?: (block: ScheduleBlock) => void;
  onSelectTime?: (day: string, time: string, location: ClinicLocationId) => void;
  onOpenDay?: (day: string) => void;
}) {
  const scroller = useRef<HTMLDivElement>(null);
  const visible = days.flatMap((day) => entriesOnDay(entries, day));
  const window = gridWindow(visible.map(entrySpan));
  const hours = hourMarks(window.start, window.end);
  const slots = slotMarks(window.start, window.end);
  const height = ((window.end - window.start) / 60) * HOUR_HEIGHT;
  const dayKey = days.join(",");
  const spansMonths = new Set(days.map((day) => day.slice(0, 7))).size > 1;
  const nowMinute = days.includes(today) ? clinicNowMinutes() : null;
  const showNow = nowMinute != null && nowMinute >= window.start && nowMinute < window.end;
  const nowTop = showNow ? ((nowMinute - window.start) / 60) * HOUR_HEIGHT : 0;

  useEffect(() => {
    const node = scroller.current;
    if (!node) return;
    const minute = scrollFocusMinute(window.start, window.end, dayKey.includes(today) ? clinicNowMinutes() : null);
    node.scrollTop = ((minute - window.start) / 60) * HOUR_HEIGHT;
  }, [dayKey, today, window.start, window.end]);

  const bookable = bookableGridSlots();
  const compact = days.length > 1;
  return (
    <div ref={scroller} className="isolate max-h-[min(42rem,calc(100vh-16rem))] w-full min-w-0 overflow-x-auto overflow-y-auto rounded-xl border border-line/80 bg-white">
      <div
        className="grid min-w-full pb-6"
        style={{
          width: days.length > 1 ? `calc(3.25rem + ${days.length} * ((100% - 3.25rem) / 5))` : undefined,
          gridTemplateColumns: `3.25rem repeat(${days.length}, minmax(0, 1fr))`,
        }}
      >
        <div className="sticky left-0 top-0 z-30 border-b border-line bg-white" />
        {days.map((day) => (
          <DayHeader key={day} day={day} today={today} showMonth={spansMonths || days.length === 1} compact={compact} onOpenDay={onOpenDay} />
        ))}
        <div className="sticky left-0 z-10 border-r border-line bg-white" style={{ height }}>
          {hours.map((hour) => (
            <div
              key={hour}
              className="absolute right-2 -translate-y-1/2 text-[11px] font-medium tabular-nums text-ink/55"
              style={{ top: ((hour * 60 - window.start) / 60) * HOUR_HEIGHT }}
            >
              {hourAxisLabel(hour)}
            </div>
          ))}
          {showNow && (
            <div className="absolute right-1 z-20 -translate-y-1/2 rounded-full bg-tide px-1.5 py-px text-[10px] font-medium tabular-nums text-white" style={{ top: nowTop }}>
              {formatNow(nowMinute)}
            </div>
          )}
        </div>
        {days.map((day) => {
          const dayEntries = entriesOnDay(entries, day);
          const visits = CLINIC_LOCATIONS.flatMap((location) =>
            placeEntries(dayEntries.filter((entry) => appointmentClinicLane(entry.appointment) === location.id)).map((placed) => ({
              ...placed,
              lane: location.id,
            })),
          );
          const closed = blocks.filter((block) => blockCoversDay(block, day));
          const weekend = clinicWeekday(day) === 0 || clinicWeekday(day) === 6;
          const isToday = day === today;
          return (
            <div key={day} className={`relative border-l border-line/80 ${isToday ? "bg-tide/[0.04]" : weekend ? "bg-paper/40" : "bg-white"}`} style={{ height }}>
              <div className="pointer-events-none absolute inset-y-0 left-1/2 z-[1] w-px bg-ink/15" aria-hidden />
              {slots.map((time, index) => (
                <div
                  key={time}
                  className={`pointer-events-none absolute inset-x-0 border-t ${index % 4 === 0 ? "border-ink/20" : "border-ink/[0.06]"}`}
                  style={{ top: (index * HOUR_HEIGHT) / 4 }}
                />
              ))}
              <div
                className="pointer-events-none absolute inset-x-0 z-[1] bg-ink/[0.04]"
                style={{
                  top: ((15 * 60 - window.start) / 60) * HOUR_HEIGHT,
                  height: ((18 * 60 + 30 - 15 * 60) / 60) * HOUR_HEIGHT,
                }}
              />
              {onSelectTime &&
                bookable.map((slot) =>
                  CLINIC_LOCATIONS.map((location, lane) => (
                    <button
                      key={`${slot.time}-${location.id}`}
                      type="button"
                      className="absolute z-[1] hover:bg-tide/[0.06]"
                      style={{
                        top: ((slot.minute - window.start) / 60) * HOUR_HEIGHT,
                        height: (slot.heightMinutes / 60) * HOUR_HEIGHT,
                        left: `${lane * 50}%`,
                        width: "50%",
                      }}
                      aria-label={`${formatQuarterLabel(slot.time)} ${location.label} ${formatClinicDay(day)}`}
                      onClick={() => onSelectTime(day, slot.time, location.id)}
                    />
                  )),
                )}
              {showNow && (
                <div className="pointer-events-none absolute inset-x-0 z-[4] border-t-2 border-tide" style={{ top: nowTop }}>
                  {isToday && <span className="absolute -left-1 -top-[5px] h-2.5 w-2.5 rounded-full bg-tide" />}
                </div>
              )}
              {closed.map((block) => {
                const box = blockBox(day, block, window.start, window.end);
                if (!box) return null;
                return (
                  <div
                    key={block.id}
                    className="absolute inset-x-1 z-[2] overflow-hidden rounded-lg border border-dashed border-clay/30 bg-paper/90 px-1.5 py-1 text-xs text-ink/70"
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
              {visits.map(({ entry, column, columnCount, span, lane }) => (
                <VisitCard
                  key={entry.key}
                  entry={entry}
                  box={eventBox(span, window.start)}
                  column={column}
                  columnCount={columnCount}
                  lane={lane}
                  onSelect={onSelect}
                />
              ))}
              {visits.length === 0 && closed.length === 0 && <p className="sr-only">No visits</p>}
            </div>
          );
        })}
      </div>
    </div>
  );
}

function DayHeader({
  day,
  today,
  showMonth,
  compact,
  onOpenDay,
}: {
  day: string;
  today: string;
  showMonth: boolean;
  compact: boolean;
  onOpenDay?: (day: string) => void;
}) {
  const heading = dayHeading(day);
  const isToday = day === today;
  const weekend = clinicWeekday(day) === 0 || clinicWeekday(day) === 6;
  return (
    <h3 className={`sticky top-0 z-20 border-b border-line ${isToday ? "bg-[#f4faf9]" : weekend ? "bg-paper/70" : "bg-white"}`}>
      <button
        type="button"
        className="flex w-full min-w-0 flex-col items-center gap-0.5 px-0.5 py-1.5 hover:bg-ink/[0.03]"
        aria-label={`Open ${formatClinicDay(day)}`}
        onClick={() => onOpenDay?.(day)}
      >
        <span className={`text-[11px] font-medium tracking-[0.14em] ${isToday ? "text-tide" : "text-ink/45"}`}>{heading.weekday}</span>
        <span className={`flex h-8 w-8 items-center justify-center rounded-full text-base font-medium tabular-nums ${isToday ? "bg-tide text-white" : "text-ink"}`}>
          {heading.day}
        </span>
        {showMonth && <span className={`text-[10px] ${isToday ? "text-tide" : "text-ink/45"}`}>{heading.month}</span>}
        <span className="mt-0.5 grid w-full min-w-0 grid-cols-2 gap-0.5">
          {CLINIC_LOCATIONS.map((location) => (
            <span key={location.id} className={`truncate text-[9px] font-semibold uppercase tracking-[0.06em] ${isToday ? "text-tide" : "text-ink/55"}`}>
              {compact ? location.label.replace(" Clinic", "") : location.label}
            </span>
          ))}
        </span>
      </button>
    </h3>
  );
}

function VisitCard({
  entry,
  box,
  column,
  columnCount,
  lane,
  onSelect,
}: {
  entry: VisitEntry;
  box: { top: number; height: number };
  column: number;
  columnCount: number;
  lane: ClinicLocationId;
  onSelect: (appointment: Appointment) => void;
}) {
  const label = appointmentTypeLabel(entry.appointment.appointment_type, entry.appointment.custom_type_name);
  const when = entry.formerSlot
    ? formatVisitTime(entry.startTime)
    : `${formatVisitTime(entry.startTime)}–${formatVisitTime(entry.appointment.end_time)}`;
  const tiny = box.height < 36;
  const roomy = box.height >= 64;
  const notes = cardNotes(entry.appointment, roomy);
  const laneBox = locationLaneBox(lane, column, columnCount);
  return (
    <button
      type="button"
      data-tone={entry.cancelled ? "cancelled" : undefined}
      data-clinic-lane={lane}
      aria-label={visitLabel(entry)}
      className={`absolute z-[3] overflow-hidden rounded-lg border text-left shadow-[0_1px_0_rgba(23,32,51,0.04)] ${tiny ? "px-1 py-px" : "px-1.5 py-1"} ${visitSurface(entry.appointment.appointment_type, entry.appointment.status, entry.cancelled)}`}
      style={{
        top: box.top + 1,
        height: Math.max(box.height - 2, 18),
        left: laneBox.left,
        width: laneBox.width,
      }}
      onClick={() => onSelect(entry.appointment)}
    >
      <span className={`absolute bottom-1 left-0.5 top-1 w-1 rounded-full ${visitAccent(entry.appointment.appointment_type, entry.cancelled)}`} aria-hidden />
      <span className="block pl-2">
        {tiny ? (
          <span className={`block truncate text-[11px] leading-tight ${entry.cancelled ? cancelledText : ""}`}>
            <span className="font-medium tabular-nums">{formatVisitTime(entry.startTime)}</span>{" "}
            <span className="font-medium">{entry.appointment.patient_name}</span>
          </span>
        ) : (
          <>
            {entry.formerSlot ? (
              <span className="block text-[9px] font-semibold uppercase tracking-wider text-ink/50">Former time</span>
            ) : entry.cancelled ? (
              <CancelledLabel compact />
            ) : null}
            <span className={`block text-[11px] font-medium tabular-nums leading-tight ${entry.cancelled ? cancelledText : "text-ink/70"}`}>{when}</span>
            <span className={`block text-[13px] font-semibold leading-tight ${roomy ? "line-clamp-2" : "truncate"} ${entry.cancelled ? cancelledText : "text-ink"}`}>
              {entry.appointment.patient_name}
            </span>
            {box.height >= 52 && (
              <span className={`block truncate text-[11px] leading-tight ${entry.cancelled ? cancelledText : "text-ink/75"}`}>{label}</span>
            )}
            {notes && !entry.cancelled && (
              <span className="mt-0.5 line-clamp-2 text-[10px] leading-snug text-ink/60">{notes}</span>
            )}
            {roomy && !entry.cancelled && (
              <span className="block capitalize text-[11px] text-ink/55">{entry.appointment.status.replace("_", " ")}</span>
            )}
          </>
        )}
      </span>
    </button>
  );
}

function clinicNowMinutes(now = new Date()): number {
  const [hour, minute] = clinicTimeInput(now.toISOString()).split(":").map(Number);
  if (Number.isNaN(hour) || Number.isNaN(minute)) return 0;
  return hour * 60 + minute;
}

function formatNow(minutes: number): string {
  const hour = Math.floor(minutes / 60);
  const minute = minutes % 60;
  const suffix = hour < 12 ? "AM" : "PM";
  const hour12 = hour % 12 || 12;
  return `${hour12}:${String(minute).padStart(2, "0")} ${suffix}`;
}

function visitLabel(visit: VisitEntry) {
  const name = visit.appointment.patient_name;
  const when = formatVisitTime(visit.startTime);
  const kind = appointmentTypeLabel(visit.appointment.appointment_type, visit.appointment.custom_type_name);
  if (visit.formerSlot) return `${name}, cancelled former time, ${when}. Opens the rescheduled appointment.`;
  if (visit.cancelled) return `${name}, cancelled, ${when}`;
  return `${name}, ${kind}, ${visit.appointment.status.replace("_", " ")}, ${when}`;
}

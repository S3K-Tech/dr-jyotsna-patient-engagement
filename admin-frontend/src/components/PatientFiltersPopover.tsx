import { FormEvent, useEffect, useId, useRef, useState } from "react";
import {
  EMPTY_FILTERS,
  GENDER_LABELS,
  MAX_AGE,
  OPT_IN_LABELS,
  STATUS_LABELS,
  UNKNOWN,
  activeFilterCount,
  validateFilters,
  type PatientFilters,
} from "../lib/patientFilters";
import type { PatientFilterOptions } from "../types";

export function FunnelIcon({ className = "h-4 w-4" }: { className?: string }) {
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
      <path d="M3 5h18l-7 8.5V19l-4 2v-7.5L3 5Z" />
    </svg>
  );
}

function count(value: number) {
  return value.toLocaleString();
}

export function PatientFiltersPopover({
  applied,
  options,
  onApply,
}: {
  applied: PatientFilters;
  options: PatientFilterOptions | null;
  onApply: (filters: PatientFilters) => void;
}) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState<PatientFilters>(applied);
  const [error, setError] = useState("");
  const wrapper = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const firstField = useRef<HTMLInputElement>(null);
  const panelId = useId();
  const titleId = useId();
  const cityListId = useId();
  const active = activeFilterCount(applied);

  useEffect(() => {
    if (!open) return;
    setDraft(applied);
    setError("");
    firstField.current?.focus();
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setOpen(false);
        trigger.current?.focus();
      }
    }
    function onPointer(event: MouseEvent) {
      if (wrapper.current && !wrapper.current.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onPointer);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onPointer);
    };
  }, [open]);

  function set(patch: Partial<PatientFilters>) {
    setDraft((current) => ({ ...current, ...patch }));
    setError("");
  }

  function apply(event: FormEvent) {
    event.preventDefault();
    const next = { ...draft, city: draft.city.trim(), age_min: draft.age_min.trim(), age_max: draft.age_max.trim() };
    const problem = validateFilters(next);
    if (problem) {
      setError(problem);
      return;
    }
    onApply(next);
    setOpen(false);
    trigger.current?.focus();
  }

  function clearAll() {
    setDraft(EMPTY_FILTERS);
    setError("");
    onApply(EMPTY_FILTERS);
    setOpen(false);
    trigger.current?.focus();
  }

  const genders = options?.genders.length
    ? options.genders
    : Object.keys(GENDER_LABELS).map((value) => ({ value, count: -1 }));
  const cityUnknown = draft.city === UNKNOWN;

  return (
    <div className="relative" ref={wrapper}>
      <button
        ref={trigger}
        type="button"
        className={`secondary inline-flex items-center gap-2 ${active ? "border-tide text-tide" : ""}`}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((value) => !value)}
      >
        <FunnelIcon />
        Filters
        {active > 0 && (
          <span className="rounded-full bg-tide px-2 py-0.5 text-xs font-medium text-white" aria-label={`${active} active`}>
            {active}
          </span>
        )}
      </button>
      {open && (
        <form
          id={panelId}
          role="dialog"
          aria-modal="false"
          aria-labelledby={titleId}
          className="panel absolute right-0 z-20 mt-2 w-[min(92vw,30rem)] space-y-4 p-5 shadow-lg"
          onSubmit={apply}
          noValidate
        >
          <h2 id={titleId} className="font-display text-2xl">Filter patients</h2>

          <fieldset className="space-y-2">
            <legend className="text-sm font-medium">Age (years, as imported)</legend>
            <div className="grid grid-cols-2 gap-3">
              <label className="space-y-1 text-sm">
                <span className="text-ink/70">Minimum</span>
                <input
                  ref={firstField}
                  type="number"
                  inputMode="numeric"
                  min={0}
                  max={MAX_AGE}
                  step={1}
                  className={draft.age_min ? "is-set" : ""}
                  value={draft.age_min}
                  disabled={draft.age_unknown}
                  onChange={(event) => set({ age_min: event.target.value })}
                />
              </label>
              <label className="space-y-1 text-sm">
                <span className="text-ink/70">Maximum</span>
                <input
                  type="number"
                  inputMode="numeric"
                  min={0}
                  max={MAX_AGE}
                  step={1}
                  className={draft.age_max ? "is-set" : ""}
                  value={draft.age_max}
                  disabled={draft.age_unknown}
                  onChange={(event) => set({ age_max: event.target.value })}
                />
              </label>
            </div>
            <label className="flex items-center gap-2 text-sm">
              <input
                className="w-auto"
                type="checkbox"
                checked={draft.age_unknown}
                onChange={(event) => set({ age_unknown: event.target.checked, age_min: "", age_max: "" })}
              />
              Only patients with no age recorded{options ? ` (${count(options.age_unknown)})` : ""}
            </label>
            <p className="text-xs text-ink/60">An age range leaves out patients whose age is not recorded.</p>
          </fieldset>

          <div className="grid gap-3 md:grid-cols-2">
            <label className="space-y-1 text-sm">
              <span className="text-ink/70">Gender</span>
              <select className={draft.gender ? "is-set" : ""} value={draft.gender} onChange={(event) => set({ gender: event.target.value })}>
                <option value="">Any gender</option>
                {genders.map((item) => (
                  <option key={item.value} value={item.value}>
                    {GENDER_LABELS[item.value] ?? item.value}{item.count >= 0 ? ` (${count(item.count)})` : ""}
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1 text-sm">
              <span className="text-ink/70">City</span>
              <input
                list={cityListId}
                className={draft.city && !cityUnknown ? "is-set" : ""}
                placeholder="Any city"
                value={cityUnknown ? "" : draft.city}
                disabled={cityUnknown}
                onChange={(event) => set({ city: event.target.value })}
              />
              <datalist id={cityListId}>
                {(options?.cities ?? []).map((item) => <option key={item.value} value={item.value}>{`${count(item.count)} patients`}</option>)}
              </datalist>
            </label>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input
              className="w-auto"
              type="checkbox"
              checked={cityUnknown}
              onChange={(event) => set({ city: event.target.checked ? UNKNOWN : "" })}
            />
            Only patients with no city recorded
          </label>

          <div className="grid gap-3 md:grid-cols-2">
            <label className="space-y-1 text-sm">
              <span className="text-ink/70">WhatsApp consent</span>
              <select className={draft.opt_in ? "is-set" : ""} value={draft.opt_in} onChange={(event) => set({ opt_in: event.target.value })}>
                <option value="">Any WhatsApp consent</option>
                {Object.entries(OPT_IN_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
            <label className="space-y-1 text-sm">
              <span className="text-ink/70">Patient status</span>
              <select className={draft.status ? "is-set" : ""} value={draft.status} onChange={(event) => set({ status: event.target.value })}>
                <option value="">Any status</option>
                {Object.entries(STATUS_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
          </div>

          {error && <p className="text-sm text-clay" role="alert">{error}</p>}
          <div className="flex flex-wrap justify-between gap-2 border-t border-line pt-4">
            <button className="secondary" type="button" onClick={clearAll}>Clear all</button>
            <div className="flex gap-2">
              <button className="secondary" type="button" onClick={() => { setOpen(false); trigger.current?.focus(); }}>Cancel</button>
              <button className="primary" type="submit">Apply filters</button>
            </div>
          </div>
        </form>
      )}
    </div>
  );
}

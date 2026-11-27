import { FormEvent, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { LoadingRow, PageHeader, StatusBadge, when } from "../components/Layout";
import { useAuth } from "../hooks/useAuth";
import { isDoctor } from "../lib/access";
import { api, downloadFile, friendlyError } from "../services/api";
import type { ImportBatch, ImportHousehold, ImportRow } from "../types";

const PAGE_SIZE = 50;
const CONFIRM_WORD = "IMPORT";

const UNMAPPED_NOTES: Record<string, string> = {
  age: "Age stays in the uploaded file only. It is a number of years, not a date of birth, so it is left off the patient record.",
  city: "City stays in the uploaded file only. Patient records have one address field, and city is not copied into it.",
  recordnumber: "Record number stays in the uploaded file only. Patient records have no record-number field.",
  fulladdress: "Full address can be matched to Address. Until it is, the patient address stays blank.",
};

function columnKey(column: string): string {
  return column.toLowerCase().replace(/[^a-z0-9]/g, "");
}

function targetsByColumn(mapping: Record<string, string>, labels: Record<string, string>): Map<string, string> {
  const assigned = new Map<string, string>();
  for (const [field, column] of Object.entries(mapping)) {
    if (column) assigned.set(column, labels[field] ?? field);
  }
  return assigned;
}

function unmappedColumns(columns: string[], mapping: Record<string, string>): string[] {
  const used = new Set(Object.values(mapping).filter(Boolean));
  return columns.filter((column) => !used.has(column));
}

function DetectedColumns({
  columns,
  mapping,
  labels,
}: {
  columns: string[];
  mapping: Record<string, string>;
  labels: Record<string, string>;
}) {
  const assigned = targetsByColumn(mapping, labels);
  const omitted = unmappedColumns(columns, mapping);
  const notes = omitted.flatMap((column) => {
    const note = UNMAPPED_NOTES[columnKey(column)];
    return note ? [note] : [];
  });
  return (
    <div className="space-y-2">
      <h3 className="font-display text-xl">Columns in this file</h3>
      <ul className="grid gap-1 text-sm md:grid-cols-2">
        {columns.map((column) => {
          const target = assigned.get(column);
          return (
            <li key={column}>
              <code>{column}</code>
              {target ? ` → ${target}` : " — left out of the patient record"}
            </li>
          );
        })}
      </ul>
      {notes.map((note) => <p key={note} className="text-sm text-ink/70">{note}</p>)}
    </div>
  );
}

const CLASS_LABELS: Record<string, string> = {
  new: "New patient",
  safe_update: "Matches existing",
  conflict: "Needs a decision",
  invalid: "Invalid",
};

export function PatientImportPage() {
  const { admin } = useAuth();
  const [batch, setBatch] = useState<ImportBatch | null>(null);
  const [history, setHistory] = useState<ImportBatch[]>([]);
  const [error, setError] = useState("");

  function loadHistory() {
    api<ImportBatch[]>("/api/patient-imports").then(setHistory).catch(() => setHistory([]));
  }

  useEffect(() => {
    if (isDoctor(admin)) loadHistory();
  }, [admin]);

  useEffect(() => {
    if (!batch || batch.status !== "committing") return;
    const timer = window.setInterval(() => {
      api<ImportBatch>(`/api/patient-imports/${batch.id}`)
        .then((next) => {
          setBatch(next);
          if (next.status !== "committing") loadHistory();
        })
        .catch(() => undefined);
    }, 2000);
    return () => window.clearInterval(timer);
  }, [batch?.id, batch?.status]);

  if (admin && !isDoctor(admin)) {
    return (
      <div>
        <PageHeader title="Import patients" />
        <p className="text-ink/70">Only the doctor can import patient records.</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader title="Import patients" action={<Link className="secondary" to="/patients">Back to patients</Link>} />
      <div className="rounded-xl border border-line bg-paper px-4 py-3 text-sm text-ink/80">
        <p>Uploading and checking a file does not change any patient records.</p>
        <p>Patients are written only after you review the dry run and confirm. No WhatsApp messages are sent by an import.</p>
        <p>Patients are imported without WhatsApp consent. Existing consent and opt-outs are never changed. Consent evidence is imported separately once its source is verified.</p>
      </div>
      {error && <p className="text-clay" role="alert">{error}</p>}
      {!batch && <Upload onUploaded={(next) => { setBatch(next); setError(""); loadHistory(); }} onError={setError} />}
      {batch && <BatchView batch={batch} onChange={(next) => { setBatch(next); loadHistory(); }} onClose={() => setBatch(null)} />}
      <History items={history} onOpen={(item) => setBatch(item)} />
    </div>
  );
}

function Upload({ onUploaded, onError }: { onUploaded: (batch: ImportBatch) => void; onError: (message: string) => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!file || busy) return;
    setBusy(true);
    onError("");
    const body = new FormData();
    body.append("file", file);
    try {
      onUploaded(await api<ImportBatch>("/api/patient-imports", { method: "POST", body }));
    } catch (err) {
      onError(friendlyError(err, "Could not upload the file."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="panel space-y-3 p-6" onSubmit={onSubmit}>
      <h2 className="font-display text-2xl">1. Upload a file</h2>
      <p className="text-sm text-ink/70">CSV (UTF-8) or Excel .xlsx, up to 20 MB. Only the first sheet of a workbook is read.</p>
      <input type="file" accept=".csv,.xlsx" onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
      <button className="primary" type="submit" disabled={!file || busy} aria-busy={busy}>{busy ? "Uploading…" : "Upload"}</button>
    </form>
  );
}

function BatchView({ batch, onChange, onClose }: { batch: ImportBatch; onChange: (batch: ImportBatch) => void; onClose: () => void }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [rowsVersion, setRowsVersion] = useState(0);

  async function act(label: string, path: string, body?: unknown) {
    setBusy(label);
    setError("");
    try {
      const next = await api<ImportBatch>(`/api/patient-imports/${batch.id}${path}`, {
        method: "POST",
        body: body === undefined ? undefined : JSON.stringify(body),
      });
      onChange(next);
      setRowsVersion((value) => value + 1);
    } catch (err) {
      setError(friendlyError(err, "That action did not complete."));
    } finally {
      setBusy("");
    }
  }

  const editable = batch.status === "uploaded" || batch.status === "validated";
  const summary = batch.summary;

  return (
    <div className="space-y-6">
      <div className="panel space-y-2 p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-display text-2xl">{batch.file_name}</h2>
          <StatusBadge value={batch.status} />
        </div>
        <p className="text-sm text-ink/70">
          {batch.total_rows.toLocaleString()} rows · {batch.file_format.toUpperCase()} · uploaded {when(batch.created_at)}
        </p>
        {batch.error_message && <p className="text-sm text-clay">{batch.error_message}</p>}
        {error && <p className="text-sm text-clay" role="alert">{error}</p>}
        <div className="flex flex-wrap gap-2 pt-2">
          {editable && (
            <button className="secondary" type="button" disabled={Boolean(busy)} onClick={() => act("discard", "/discard")}>
              {busy === "discard" ? "Discarding…" : "Discard this import"}
            </button>
          )}
          {(batch.status === "committed" || batch.status === "rolled_back") && (
            <button className="secondary" type="button" disabled={Boolean(busy)} onClick={() => act("purge", "/purge-staging")}>
              {busy === "purge" ? "Removing…" : "Remove copied file values"}
            </button>
          )}
          <button className="secondary" type="button" onClick={onClose}>Close</button>
        </div>
      </div>

      {editable && <Mapping batch={batch} busy={busy === "validate"} onValidate={(body) => act("validate", "/validate", body)} />}
      {summary && <Summary batch={batch} />}
      {batch.status === "validated" && summary && (
        <BulkSeparate batch={batch} version={rowsVersion} onApplied={(next) => { onChange(next); setRowsVersion((value) => value + 1); }} />
      )}
      {summary && <Rows batch={batch} version={rowsVersion} onResolved={(next) => onChange(next)} />}
      {batch.status === "validated" && summary && summary.households > 0 && (
        <Households batch={batch} version={rowsVersion} onChange={(next) => { onChange(next); setRowsVersion((value) => value + 1); }} />
      )}
      {batch.status === "validated" && summary && (
        <Confirm batch={batch} busy={busy === "commit"} onConfirm={() => act("commit", "/commit", { confirm: true, expected_create: summary.to_create, expected_update: summary.to_update })} />
      )}
      {batch.status === "failed" && summary && (
        <div className="panel space-y-2 p-6">
          <p className="text-sm">The import stopped part-way. Rows already written are kept and will not be repeated.</p>
          <button className="primary" type="button" disabled={Boolean(busy)} onClick={() => act("commit", "/commit", { confirm: true, expected_create: summary.to_create, expected_update: summary.to_update })}>
            Resume import
          </button>
        </div>
      )}
      {(batch.status === "committing" || batch.status === "committed" || batch.status === "failed") && <Progress batch={batch} />}
      {(batch.status === "committed" || batch.status === "failed") && <Rollback busy={busy === "rollback"} onRollback={() => act("rollback", "/rollback", { confirm: true })} />}
      {batch.rollback_summary && <RollbackResult batch={batch} />}
    </div>
  );
}

function Mapping({ batch, busy, onValidate }: { batch: ImportBatch; busy: boolean; onValidate: (body: unknown) => void }) {
  const [mapping, setMapping] = useState<Record<string, string>>(batch.column_mapping ?? {});
  const [dateOrder, setDateOrder] = useState(batch.options?.date_order ?? "auto");
  const [international, setInternational] = useState(Boolean(batch.options?.allow_international));

  useEffect(() => {
    setMapping(batch.column_mapping ?? {});
  }, [batch.id]);

  const used = new Set(Object.values(mapping).filter(Boolean));

  return (
    <form
      className="panel space-y-4 p-6"
      onSubmit={(event) => {
        event.preventDefault();
        onValidate({ mapping, date_order: dateOrder, allow_international: international });
      }}
    >
      <h2 className="font-display text-2xl">2. Match columns and run a dry run</h2>
      <DetectedColumns columns={batch.source_columns} mapping={mapping} labels={batch.target_fields} />
      <p className="text-sm text-ink/70">Leave a field unmatched if the file does not have it. The list above follows the choices in this form.</p>
      <div className="grid gap-3 md:grid-cols-2">
        {Object.entries(batch.target_fields).map(([field, label]) => (
          <label key={field} className="space-y-1 text-sm">
            <span className="text-ink/70">{label}</span>
            <select
              className={mapping[field] ? "is-set" : ""}
              value={mapping[field] ?? ""}
              onChange={(event) => setMapping((current) => ({ ...current, [field]: event.target.value }))}
            >
              <option value="">Not in file</option>
              {batch.source_columns.map((column) => (
                <option key={column} value={column} disabled={used.has(column) && mapping[field] !== column}>{column}</option>
              ))}
            </select>
          </label>
        ))}
      </div>
      <div className="grid gap-3 md:grid-cols-2">
        <label className="space-y-1 text-sm">
          <span className="text-ink/70">Dates written like 03/04/1990 are</span>
          <select value={dateOrder} onChange={(event) => setDateOrder(event.target.value)}>
            <option value="auto">Unclear — flag them for review</option>
            <option value="dmy">Day / month / year</option>
            <option value="mdy">Month / day / year</option>
          </select>
        </label>
        <label className="flex items-center gap-2 self-end text-sm">
          <input className="w-auto" type="checkbox" checked={international} onChange={(event) => setInternational(event.target.checked)} />
          Accept non-Indian country codes
        </label>
      </div>
      <button className="primary" type="submit" disabled={busy} aria-busy={busy}>{busy ? "Checking…" : "Run dry run"}</button>
    </form>
  );
}

function Count({ label, value, tone = "" }: { label: string; value: number; tone?: string }) {
  return (
    <div className="rounded-xl border border-line px-4 py-3">
      <p className="text-xs text-ink/60">{label}</p>
      <p className={`text-2xl ${tone}`}>{value.toLocaleString()}</p>
    </div>
  );
}

function Summary({ batch }: { batch: ImportBatch }) {
  const summary = batch.summary!;
  const [error, setError] = useState("");
  const issues = Object.entries(summary.issue_counts).sort((a, b) => b[1] - a[1]);

  return (
    <div className="panel space-y-4 p-6">
      <h2 className="font-display text-2xl">Dry run result</h2>
      <DetectedColumns columns={batch.source_columns} mapping={batch.column_mapping ?? {}} labels={batch.target_fields} />
      <div className="grid gap-3 md:grid-cols-4">
        <Count label="Rows in file" value={summary.total} />
        <Count label="New patients" value={summary.new} />
        <Count label="Match existing patients" value={summary.safe_update} />
        <Count label="Invalid (left out)" value={summary.invalid} tone={summary.invalid ? "text-clay" : ""} />
        <Count label="Duplicate rows (skipped)" value={summary.duplicates_skipped} />
        <Count label="Awaiting a decision" value={summary.awaiting_decision} tone={summary.awaiting_decision ? "text-clay" : ""} />
        <Count label="Separate patients, flagged for review" value={summary.flagged_for_review} />
        <Count label="Will be created" value={summary.to_create} />
        <Count label="Will be updated" value={summary.to_update} />
        <Count label="Already up to date" value={summary.unchanged} />
        <Count label="Will be left out" value={summary.to_skip} />
      </div>
      <h3 className="font-display text-xl">WhatsApp consent</h3>
      <p className="text-sm text-ink/70">
        {summary.consent_grant > 0
          ? `${summary.consent_grant.toLocaleString()} rows carry documented consent.`
          : "No consent is imported. These patients will not receive campaigns until consent is recorded."}
      </p>
      <h3 className="font-display text-xl">Shared phone numbers</h3>
      <p className="text-sm text-ink/70">
        {summary.shared_phone_rows.toLocaleString()} new patients share a phone with another patient. They are kept as separate records.
        {summary.households > 0 && ` ${summary.households.toLocaleString()} new numbers are shared within this file; ${summary.households_needing_contact.toLocaleString()} still need a WhatsApp contact.`}
      </p>
      {issues.length > 0 && (
        <details>
          <summary className="cursor-pointer text-sm">Issues found ({issues.length} kinds)</summary>
          <ul className="mt-2 grid gap-1 text-sm md:grid-cols-2">
            {issues.map(([code, count]) => <li key={code}><code>{code}</code>: {count.toLocaleString()}</li>)}
          </ul>
        </details>
      )}
      {error && <p className="text-sm text-clay">{error}</p>}
      <div className="flex flex-wrap gap-2">
        {REPORTS.map(([kind, label]) => (
          <button
            key={kind}
            className="secondary"
            type="button"
            onClick={() => downloadFile(`/api/patient-imports/${batch.id}/report.csv?kind=${kind}`, `import-${batch.id.slice(0, 8)}-${kind}.csv`).catch((err) => setError(friendlyError(err, "Could not download the report.")))}
          >
            {label}
          </button>
        ))}
      </div>
    </div>
  );
}

const REPORTS = [
  ["issues", "Download invalid and conflicting rows"],
  ["skipped", "Download rows left out"],
  ["review", "Download separate patients flagged for review"],
] as const;

type BulkPreview = { eligible_rows: number; eligible_groups: number; held_for_review: Record<string, number> };

const HELD_LABELS: Record<string, string> = {
  existing_patient_on_phone: "share a phone with an existing patient",
  missing_birth_date: "have no date of birth",
  other_conflict: "have another conflict",
};

function BulkSeparate({ batch, version, onApplied }: { batch: ImportBatch; version: number; onApplied: (batch: ImportBatch) => void }) {
  const [preview, setPreview] = useState<BulkPreview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    setPreview(null);
  }, [batch.id, version]);

  if ((batch.summary?.issue_counts.in_file_same_name_different_dob ?? 0) === 0) return null;

  async function load() {
    setError("");
    try {
      setPreview(await api<BulkPreview>(`/api/patient-imports/${batch.id}/bulk/separate-different-dob`));
    } catch (err) {
      setError(friendlyError(err, "Could not preview the decision."));
    }
  }

  async function apply() {
    if (!preview) return;
    setBusy(true);
    setError("");
    try {
      onApplied(await api<ImportBatch>(`/api/patient-imports/${batch.id}/bulk/separate-different-dob`, {
        method: "POST",
        body: JSON.stringify({ confirm: true, expected: preview.eligible_rows }),
      }));
    } catch (err) {
      setError(friendlyError(err, "Could not apply the decision."));
    } finally {
      setBusy(false);
    }
  }

  const held = Object.entries(preview?.held_for_review ?? {}).filter(([, count]) => count > 0);
  return (
    <div className="panel space-y-3 p-6">
      <h2 className="font-display text-2xl">Same name and phone, different dates of birth</h2>
      <p className="text-sm text-ink/70">
        These may be different family members. You can import them as separate patients. Each one is flagged for review and its original file values are kept.
        Nothing is merged. Repeated rows with the same date of birth stay skipped.
      </p>
      {!preview && <button className="secondary" type="button" onClick={load}>Preview this decision</button>}
      {preview && (
        <div className="space-y-2 text-sm">
          <p>{preview.eligible_rows.toLocaleString()} rows in {preview.eligible_groups.toLocaleString()} groups would be imported as separate patients.</p>
          {held.map(([reason, count]) => <p key={reason} className="text-ink/70">{count.toLocaleString()} rows {HELD_LABELS[reason] ?? reason} and stay for manual review.</p>)}
          <button className="primary" type="button" disabled={busy || preview.eligible_rows === 0} aria-busy={busy} onClick={apply}>
            {busy ? "Applying…" : `Import ${preview.eligible_rows.toLocaleString()} rows as separate patients`}
          </button>
        </div>
      )}
      {error && <p className="text-sm text-clay">{error}</p>}
    </div>
  );
}

function Households({ batch, version, onChange }: { batch: ImportBatch; version: number; onChange: (batch: ImportBatch) => void }) {
  const [items, setItems] = useState<ImportHousehold[]>([]);
  const [total, setTotal] = useState(0);
  const [offset, setOffset] = useState(0);
  const [undecided, setUndecided] = useState(true);
  const [preview, setPreview] = useState<{ households: number; patients: number } | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const size = 10;

  useEffect(() => {
    const params = new URLSearchParams({ limit: String(size), offset: String(offset), undecided: String(undecided) });
    api<{ items: ImportHousehold[]; total: number }>(`/api/patient-imports/${batch.id}/households?${params}`)
      .then((result) => { setItems(result.items); setTotal(result.total); })
      .catch((err) => setError(friendlyError(err, "Could not load shared numbers.")));
    setPreview(null);
  }, [batch.id, version, offset, undecided]);

  async function choose(phone: string, rowId: string | null) {
    setError("");
    try {
      onChange(await api<ImportBatch>(`/api/patient-imports/${batch.id}/households/contact`, {
        method: "POST",
        body: JSON.stringify(rowId ? { phone, row_id: rowId } : { phone, household_contact: true }),
      }));
    } catch (err) {
      setError(friendlyError(err, "Could not save the contact."));
    }
  }

  async function applyBulk() {
    if (!preview) return;
    setBusy(true);
    setError("");
    try {
      onChange(await api<ImportBatch>(`/api/patient-imports/${batch.id}/bulk/household-contacts`, {
        method: "POST",
        body: JSON.stringify({ confirm: true, expected: preview.households }),
      }));
    } catch (err) {
      setError(friendlyError(err, "Could not apply the decision."));
    } finally {
      setBusy(false);
    }
  }

  const summary = batch.summary!;
  return (
    <div className="panel space-y-3 p-6">
      <h2 className="font-display text-2xl">WhatsApp contact for shared numbers</h2>
      <p className="text-sm text-ink/70">
        Each phone number needs one WhatsApp contact for incoming messages and campaigns. Choose the family member who uses WhatsApp, or create a separate
        household contact that is not any family member. Family members always keep their own records and appointment reminders.
      </p>
      <p className="text-sm">{summary.households_needing_contact.toLocaleString()} of {summary.households.toLocaleString()} shared numbers still need a contact.</p>
      {summary.households_needing_contact > 0 && (
        <div className="space-y-2 rounded-xl border border-line p-3 text-sm">
          {!preview ? (
            <button className="secondary" type="button" onClick={() => api<{ households: number; patients: number }>(`/api/patient-imports/${batch.id}/bulk/household-contacts`).then(setPreview).catch((err) => setError(friendlyError(err, "Could not preview.")))}>
              Preview: create a household contact for every number still undecided
            </button>
          ) : (
            <>
              <p>This creates {preview.households.toLocaleString()} household contacts for {preview.patients.toLocaleString()} patients. No family member becomes the contact.</p>
              <button className="primary" type="button" disabled={busy || preview.households === 0} aria-busy={busy} onClick={applyBulk}>
                {busy ? "Applying…" : `Create ${preview.households.toLocaleString()} household contacts`}
              </button>
            </>
          )}
        </div>
      )}
      <label className="flex items-center gap-2 text-sm">
        <input className="w-auto" type="checkbox" checked={undecided} onChange={(event) => { setUndecided(event.target.checked); setOffset(0); }} />
        Show only numbers without a contact
      </label>
      {error && <p className="text-sm text-clay">{error}</p>}
      <ul className="space-y-3">
        {items.map((household) => (
          <li key={household.phone} className="rounded-xl border border-line p-3 text-sm">
            <p className="font-medium">{household.phone}</p>
            <ul className="my-2 space-y-1">
              {household.members.map((member) => (
                <li key={member.row_id} className="flex flex-wrap items-center gap-2">
                  <span>Row {member.row_number}: {member.name ?? "—"}{member.date_of_birth ? `, born ${member.date_of_birth}` : ""}{member.needs_review ? " (flagged for review)" : ""}</span>
                  {member.is_contact ? <span className="text-tide">WhatsApp contact</span> : (
                    <button className="secondary" type="button" onClick={() => choose(household.phone, member.row_id)}>Make contact</button>
                  )}
                </li>
              ))}
            </ul>
            {household.decision === "household_contact" ? (
              <p className="text-tide">A separate household contact will be created.</p>
            ) : (
              <button className="secondary" type="button" onClick={() => choose(household.phone, null)}>Use a separate household contact</button>
            )}
          </li>
        ))}
        {items.length === 0 && <li className="text-sm text-ink/60">No numbers to show.</li>}
      </ul>
      {total > size && (
        <div className="flex items-center gap-2 text-sm">
          <button className="secondary" type="button" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - size))}>Previous</button>
          <span>{offset + 1}–{Math.min(offset + size, total)} of {total.toLocaleString()}</span>
          <button className="secondary" type="button" disabled={offset + size >= total} onClick={() => setOffset(offset + size)}>Next</button>
        </div>
      )}
    </div>
  );
}

function Rows({ batch, version, onResolved }: { batch: ImportBatch; version: number; onResolved: (batch: ImportBatch) => void }) {
  const [rows, setRows] = useState<ImportRow[]>([]);
  const [total, setTotal] = useState(0);
  const [filter, setFilter] = useState("view:awaiting");
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const request = useRef(0);
  const decidable = batch.status === "validated";

  useEffect(() => {
    const id = ++request.current;
    setLoading(true);
    const params = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(offset) });
    if (filter.startsWith("view:")) params.set("view", filter.slice(5));
    else if (filter) params.set("classification", filter);
    api<{ items: ImportRow[]; total: number }>(`/api/patient-imports/${batch.id}/rows?${params}`)
      .then((result) => {
        if (id !== request.current) return;
        setRows(result.items);
        setTotal(result.total);
      })
      .catch((err) => id === request.current && setError(friendlyError(err, "Could not load rows.")))
      .finally(() => id === request.current && setLoading(false));
  }, [batch.id, filter, offset, version]);

  async function resolve(row: ImportRow, resolution: string) {
    setError("");
    try {
      const updated = await api<ImportRow>(`/api/patient-imports/${batch.id}/rows/${row.id}/resolution`, {
        method: "POST",
        body: JSON.stringify({ resolution }),
      });
      setRows((current) => current.map((item) => (item.id === updated.id ? updated : item)));
      onResolved(await api<ImportBatch>(`/api/patient-imports/${batch.id}`));
    } catch (err) {
      setError(friendlyError(err, "Could not save that decision."));
    }
  }

  return (
    <div className="panel space-y-3 p-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-display text-2xl">Rows</h2>
        <select className="w-auto" value={filter} onChange={(event) => { setFilter(event.target.value); setOffset(0); }}>
          <option value="view:awaiting">Awaiting a decision</option>
          <option value="view:separate">Separate patients (flagged)</option>
          <option value="view:duplicates">Duplicate rows (skipped)</option>
          <option value="invalid">Invalid</option>
          <option value="view:skipped">All rows left out</option>
          <option value="new">New patients</option>
          <option value="safe_update">Match existing</option>
          <option value="">All rows</option>
        </select>
      </div>
      {error && <p className="text-sm text-clay">{error}</p>}
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="text-ink/60">
            <tr>
              <th className="px-2 py-2">Row</th>
              <th>Result</th>
              <th>Name</th>
              <th>Phone</th>
              <th>Issues</th>
              <th>Decision</th>
            </tr>
          </thead>
          <tbody>
            {loading && rows.length === 0 && <LoadingRow cols={6} label="Loading rows…" />}
            {rows.map((row) => (
              <tr key={row.id} className="border-t border-line align-top">
                <td className="px-2 py-2">{row.row_number}</td>
                <td>{CLASS_LABELS[row.classification ?? ""] ?? "—"}{row.result !== "pending" ? ` · ${row.result}` : ""}</td>
                <td>{row.preview?.name ?? "—"}</td>
                <td>{row.preview?.phone ?? "—"}</td>
                <td className="max-w-md">
                  {row.issues.length === 0 ? "—" : (
                    <ul className="space-y-1">
                      {row.issues.map((issue, index) => <li key={index} className={issue.severity === "error" || issue.severity === "conflict" ? "text-clay" : "text-ink/70"}>{issue.message}</li>)}
                    </ul>
                  )}
                </td>
                <td>
                  {row.classification === "conflict" && decidable && !row.issues.some((issue) => issue.code === "duplicate_in_file") ? (
                    <select className="w-auto" value={row.resolution === "separate_patient" ? "import_as_new" : row.resolution ?? "undecided"} onChange={(event) => resolve(row, event.target.value)}>
                      <option value="undecided">Undecided (left out)</option>
                      <option value="skip">Skip</option>
                      <option value="import_as_new">Import as a separate patient</option>
                    </select>
                  ) : row.issues.some((issue) => issue.code === "duplicate_in_file") ? "Skipped (duplicate)" : (row.resolution ?? "—")}
                </td>
              </tr>
            ))}
            {!loading && rows.length === 0 && <tr><td className="px-2 py-4 text-ink/60" colSpan={6}>No rows.</td></tr>}
          </tbody>
        </table>
      </div>
      {total > PAGE_SIZE && (
        <div className="flex items-center gap-2 text-sm">
          <button className="secondary" type="button" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>Previous</button>
          <span>{offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {total.toLocaleString()}</span>
          <button className="secondary" type="button" disabled={offset + PAGE_SIZE >= total} onClick={() => setOffset(offset + PAGE_SIZE)}>Next</button>
        </div>
      )}
    </div>
  );
}

function Confirm({ batch, busy, onConfirm }: { batch: ImportBatch; busy: boolean; onConfirm: () => void }) {
  const summary = batch.summary!;
  const [checked, setChecked] = useState(false);
  const [typed, setTyped] = useState("");
  const needsContact = summary.households_needing_contact > 0;
  const ready = !needsContact && checked && typed.trim() === CONFIRM_WORD && summary.to_create + summary.to_update > 0;

  return (
    <div className="panel space-y-3 p-6">
      <h2 className="font-display text-2xl">3. Confirm the import</h2>
      <p className="text-sm">
        This will create {summary.to_create.toLocaleString()} patients and update {summary.to_update.toLocaleString()} existing patients.
        {summary.to_skip.toLocaleString()} rows are left out (invalid, duplicate or undecided).
        {unmappedColumns(batch.source_columns, batch.column_mapping ?? {}).length > 0 &&
          ` These columns stay out of the patient record: ${unmappedColumns(batch.source_columns, batch.column_mapping ?? {}).join(", ")}.`}
        {summary.household_contacts_to_create > 0 && ` ${summary.household_contacts_to_create.toLocaleString()} household contacts will be created.`} No WhatsApp messages will be sent.
      </p>
      {needsContact && <p className="text-sm text-clay">Choose a WhatsApp contact for the remaining {summary.households_needing_contact.toLocaleString()} shared numbers first.</p>}
      <label className="flex items-center gap-2 text-sm">
        <input className="w-auto" type="checkbox" checked={checked} onChange={(event) => setChecked(event.target.checked)} />
        I have reviewed the dry run and the report.
      </label>
      <input placeholder={`Type ${CONFIRM_WORD} to confirm`} value={typed} onChange={(event) => setTyped(event.target.value)} />
      <button className="primary" type="button" disabled={!ready || busy} aria-busy={busy} onClick={onConfirm}>
        {busy ? "Starting…" : "Import patients"}
      </button>
    </div>
  );
}

function Progress({ batch }: { batch: ImportBatch }) {
  const planned = batch.summary ? batch.summary.to_create + batch.summary.safe_update : batch.total_rows;
  const done = batch.processed_rows;
  const percent = planned ? Math.min(100, Math.round((done / planned) * 100)) : 0;
  return (
    <div className="panel space-y-2 p-6" role="status">
      <h2 className="font-display text-2xl">{batch.status === "committing" ? "Importing…" : "Import result"}</h2>
      {batch.status === "committing" && (
        <div className="h-2 w-full rounded bg-line"><div className="h-2 rounded bg-ink" style={{ width: `${percent}%` }} /></div>
      )}
      <p className="text-sm">
        Created {batch.created_count.toLocaleString()} · Updated {batch.updated_count.toLocaleString()} · Unchanged {batch.unchanged_count.toLocaleString()} · Skipped {batch.skipped_count.toLocaleString()}
      </p>
    </div>
  );
}

function Rollback({ busy, onRollback }: { busy: boolean; onRollback: () => void }) {
  const [typed, setTyped] = useState("");
  return (
    <div className="panel space-y-3 p-6">
      <h2 className="font-display text-2xl">Undo this import</h2>
      <p className="text-sm text-ink/70">
        Removes patients this import created, unless they have since had appointments, messages, campaigns, preferences, consent changes or edits.
        Fields this import filled in are cleared only if nobody has changed them since. Anything kept is listed afterwards.
      </p>
      <input placeholder="Type UNDO to confirm" value={typed} onChange={(event) => setTyped(event.target.value)} />
      <button className="secondary" type="button" disabled={typed.trim() !== "UNDO" || busy} aria-busy={busy} onClick={onRollback}>
        {busy ? "Undoing…" : "Undo import"}
      </button>
    </div>
  );
}

function RollbackResult({ batch }: { batch: ImportBatch }) {
  const summary = batch.rollback_summary!;
  return (
    <div className="panel space-y-2 p-6">
      <h2 className="font-display text-2xl">Undo result</h2>
      <ul className="text-sm">
        {Object.entries(summary.outcomes).map(([key, value]) => <li key={key}>{key.replace(/_/g, " ")}: {value.toLocaleString()}</li>)}
      </ul>
      {Object.keys(summary.kept_because).length > 0 && (
        <ul className="text-sm text-ink/70">
          {Object.entries(summary.kept_because).map(([key, value]) => <li key={key}>Kept because of {key}: {value.toLocaleString()}</li>)}
        </ul>
      )}
    </div>
  );
}

function History({ items, onOpen }: { items: ImportBatch[]; onOpen: (batch: ImportBatch) => void }) {
  if (items.length === 0) return null;
  return (
    <div className="panel overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="text-ink/60">
          <tr>
            <th className="px-4 py-3">File</th>
            <th>Rows</th>
            <th>Uploaded</th>
            <th>Status</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.id} className="border-t border-line">
              <td className="px-4 py-3">{item.file_name}</td>
              <td>{item.total_rows.toLocaleString()}</td>
              <td>{when(item.created_at)}</td>
              <td><StatusBadge value={item.status} /></td>
              <td><button className="secondary" type="button" onClick={() => onOpen(item)}>Open</button></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

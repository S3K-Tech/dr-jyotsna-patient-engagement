import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { PageHeader, LoadingBlock } from "../components/Layout";
import { api } from "../services/api";
import { FAQ_CATEGORIES, labelFor, type FaqAnswerStatus, type FaqItem, type FaqPreview, type FaqTestResult } from "../types";

const emptyForm = {
  category: "rhinoplasty",
  question: "",
  short_label: "",
  summary: "",
  read_more: "",
  answer: "",
  verification_resolved: false,
  keywords: "",
  follow_up_slugs: [] as string[],
  active: true,
  approved: false,
};

type Filter = "all" | "shown" | "needs_answer" | "needs_review" | "off";

const FILTERS: Array<[Filter, string]> = [
  ["all", "All"],
  ["shown", "Shown on WhatsApp"],
  ["needs_answer", "Needs answer"],
  ["needs_review", "Needs review"],
  ["off", "Turned off"],
];

const STATUS_BADGE: Record<FaqAnswerStatus, [string, string]> = {
  needs_answer: ["Needs answer", "bg-rose-100 text-rose-900"],
  needs_review: ["Needs review", "bg-amber-100 text-amber-950"],
  approved: ["Approved", "bg-emerald-100 text-emerald-900"],
};

function matchesFilter(item: FaqItem, filter: Filter) {
  if (filter === "shown") return item.shown_to_patients;
  if (filter === "needs_answer") return item.answer_status === "needs_answer";
  if (filter === "needs_review") return item.answer_status === "needs_review";
  if (filter === "off") return !item.active;
  return true;
}

function hiddenReason(item: FaqItem) {
  if (item.answer_status === "needs_answer") return "Hidden from WhatsApp until an answer is written and approved";
  if (item.answer_status === "needs_review") return "Hidden from WhatsApp until approved";
  if (!item.active) return "Hidden from WhatsApp because it is turned off";
  return "";
}

export function FaqPage() {
  const [items, setItems] = useState<FaqItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [filter, setFilter] = useState<Filter>("all");
  const [editing, setEditing] = useState<FaqItem | null>(null);
  const [creating, setCreating] = useState(false);
  const [preview, setPreview] = useState<{ title: string; data: FaqPreview } | null>(null);
  const [pending, setPending] = useState<Record<string, true>>({});
  const locks = useRef(new Set<string>());

  function load() {
    return api<FaqItem[]>("/api/faqs").then(setItems);
  }

  useEffect(() => {
    load()
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  async function run(key: string, task: () => Promise<void>) {
    if (locks.current.has(key)) return;
    locks.current.add(key);
    setPending((current) => ({ ...current, [key]: true }));
    setError("");
    try {
      await task();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update");
    } finally {
      locks.current.delete(key);
      setPending((current) => {
        const next = { ...current };
        delete next[key];
        return next;
      });
    }
  }

  const counts = useMemo(
    () => Object.fromEntries(FILTERS.map(([value]) => [value, items.filter((item) => matchesFilter(item, value)).length])),
    [items],
  );

  const grouped = useMemo(() => {
    return FAQ_CATEGORIES.map(([value, label]) => ({
      value,
      label,
      all: items.filter((item) => item.category === value),
      items: items.filter((item) => item.category === value && matchesFilter(item, filter)),
    })).filter((group) => group.items.length > 0);
  }, [items, filter]);

  async function move(group: FaqItem[], item: FaqItem, direction: -1 | 1) {
    const index = group.findIndex((entry) => entry.id === item.id);
    const next = index + direction;
    if (index < 0 || next < 0 || next >= group.length) return;
    const ids = group.map((entry) => entry.id);
    [ids[index], ids[next]] = [ids[next], ids[index]];
    await run(`${item.id}:move:${direction}`, async () => {
      setItems(await api<FaqItem[]>("/api/faqs/reorder", { method: "POST", body: JSON.stringify({ ids }) }));
    });
  }

  async function patch(item: FaqItem, body: Record<string, unknown>, action: string) {
    await run(`${item.id}:${action}`, async () => {
      await api(`/api/faqs/${item.id}`, { method: "PATCH", body: JSON.stringify(body) });
      await load();
    });
  }

  async function remove(item: FaqItem) {
    if (!window.confirm(`Delete “${item.question}”? Patients will no longer receive this answer.`)) return;
    await run(`${item.id}:delete`, async () => {
      await api(`/api/faqs/${item.id}`, { method: "DELETE" });
      await load();
    });
  }

  async function openPreview(title: string, path: string, key: string) {
    await run(key, async () => {
      setPreview({ title, data: await api<FaqPreview>(path) });
    });
  }

  return (
    <div>
      <PageHeader
        title="FAQ management"
        action={
          <div className="flex flex-wrap gap-2">
            <button className="secondary" type="button" disabled={Boolean(pending.welcome)} aria-busy={Boolean(pending.welcome)} onClick={() => openPreview("Welcome message", "/api/faqs/welcome-preview", "welcome")}>
              {pending.welcome ? "Loading…" : "Preview welcome message"}
            </button>
            <button className="primary" type="button" onClick={() => { setCreating(true); setEditing(null); }}>
              Add FAQ
            </button>
          </div>
        }
      />
      <p className="mb-4 max-w-3xl rounded-xl bg-paper px-4 py-3 text-sm text-ink/80 ring-1 ring-line">
        The WhatsApp assistant only sends answers saved here. Patients see a question only when it is
        <strong> turned on</strong>, has an <strong>answer</strong>, and is <strong>approved</strong>. Fees, address, hours, contact details, and credentials stay hidden until you write and approve them.
      </p>
      <FaqTester />
      {error && <p className="mb-4 text-clay">{error}</p>}

      <div className="mb-5 flex flex-wrap gap-2">
        {FILTERS.map(([value, label]) => (
          <button
            key={value}
            type="button"
            aria-pressed={filter === value}
            onClick={() => setFilter(value)}
            className={`rounded-full border px-3 py-1.5 text-sm transition-colors ${
              filter === value ? "border-deep bg-deep text-white" : "border-line bg-white text-ink/80 hover:bg-paper"
            }`}
          >
            {label} <span className="opacity-70">({counts[value] ?? 0})</span>
          </button>
        ))}
      </div>

      <div className="space-y-6">
        {grouped.map((group) => (
          <section key={group.value} className="panel overflow-hidden">
            <h2 className="border-b border-line px-5 py-4 font-display text-2xl">{group.label}</h2>
            <div className="divide-y divide-line">
              {group.items.map((item) => {
                const [statusLabel, statusTone] = STATUS_BADGE[item.answer_status];
                const position = group.all.findIndex((entry) => entry.id === item.id);
                const reason = hiddenReason(item);
                const rowBusy = Object.keys(pending).some((key) => key.startsWith(`${item.id}:`));
                return (
                  <article key={item.id} className="px-5 py-4">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2 text-xs">
                          <span className={`rounded-full px-2 py-1 font-medium ${statusTone}`}>{statusLabel}</span>
                          <span className={`rounded-full px-2 py-1 ${item.active ? "bg-sky-100 text-sky-900" : "bg-stone-200 text-stone-700"}`}>
                            {item.active ? "Active" : "Inactive"}
                          </span>
                          <span className="rounded-full bg-stone-100 px-2 py-1 text-stone-700">{labelFor(FAQ_CATEGORIES, item.category)}</span>
                        </div>
                        <h3 className="mt-2 font-medium">{item.question}</h3>
                        {item.summary.trim() || item.read_more.trim() ? (
                          <div className="mt-1 space-y-2 text-sm text-ink/70">
                            {item.summary.trim() && (
                              <p className="whitespace-pre-wrap"><span className="font-medium text-ink">Summary. </span>{item.summary}</p>
                            )}
                            {item.read_more.trim() && (
                              <p className="whitespace-pre-wrap"><span className="font-medium text-ink">Read more. </span>{item.read_more}</p>
                            )}
                          </div>
                        ) : item.answer.trim() ? (
                          <p className="mt-1 whitespace-pre-wrap text-sm text-ink/70">{item.answer}</p>
                        ) : (
                          <p className="mt-1 text-sm italic text-rose-800">No answer yet.</p>
                        )}
                        {item.verification_required && !item.verification_resolved && (
                          <p className="mt-1 text-xs text-amber-900">Clinic verification is still required.</p>
                        )}
                        <p className={`mt-2 text-xs ${item.shown_to_patients ? "text-emerald-800" : "text-ink/60"}`}>
                          {item.shown_to_patients ? "Shown on WhatsApp" : reason}
                        </p>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {item.answer_status === "needs_answer" ? (
                          <button className="primary" type="button" onClick={() => { setEditing(item); setCreating(false); }}>
                            Write answer
                          </button>
                        ) : (
                          <button className="secondary" type="button" onClick={() => { setEditing(item); setCreating(false); }}>
                            Edit
                          </button>
                        )}
                        {item.verification_required && !item.verification_resolved && (
                          <button className="secondary" type="button" disabled={rowBusy} onClick={() => patch(item, { verification_resolved: true }, "verify")}>
                            {pending[`${item.id}:verify`] ? "Saving…" : "Mark verified"}
                          </button>
                        )}
                        {item.answer_status === "needs_review" && (
                          <button className="primary" type="button" disabled={rowBusy || (item.verification_required && !item.verification_resolved)} aria-busy={Boolean(pending[`${item.id}:approve`])} onClick={() => patch(item, { approved: true }, "approve")}>
                            {pending[`${item.id}:approve`] ? "Approving…" : "Approve"}
                          </button>
                        )}
                        <button className="secondary" type="button" disabled={rowBusy} aria-busy={Boolean(pending[`${item.id}:active`])} onClick={() => patch(item, { active: !item.active }, "active")}>
                          {pending[`${item.id}:active`] ? "Saving…" : item.active ? "Deactivate" : "Activate"}
                        </button>
                        <button className="secondary" type="button" disabled={rowBusy} aria-busy={Boolean(pending[`${item.id}:preview`])} onClick={() => openPreview(item.question, `/api/faqs/${item.id}/preview`, `${item.id}:preview`)}>
                          {pending[`${item.id}:preview`] ? "Loading…" : "Preview"}
                        </button>
                        <button className="secondary" type="button" title="Move up" aria-busy={Boolean(pending[`${item.id}:move:-1`])} onClick={() => move(group.all, item, -1)} disabled={position === 0 || rowBusy}>
                          {pending[`${item.id}:move:-1`] ? "…" : "↑"}
                        </button>
                        <button className="secondary" type="button" title="Move down" aria-busy={Boolean(pending[`${item.id}:move:1`])} onClick={() => move(group.all, item, 1)} disabled={position === group.all.length - 1 || rowBusy}>
                          {pending[`${item.id}:move:1`] ? "…" : "↓"}
                        </button>
                        <button className="secondary" type="button" disabled={rowBusy} aria-busy={Boolean(pending[`${item.id}:delete`])} onClick={() => remove(item)}>
                          {pending[`${item.id}:delete`] ? "Deleting…" : "Delete"}
                        </button>
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          </section>
        ))}
        {loading && items.length === 0 && <LoadingBlock label="Loading saved answers…" />}
        {!loading && items.length === 0 && <p className="text-ink/60">No saved answers yet.</p>}
        {items.length > 0 && grouped.length === 0 && <p className="text-ink/60">Nothing in this view.</p>}
      </div>

      {(creating || editing) && (
        <FaqForm
          initial={editing}
          choices={items}
          onClose={() => { setCreating(false); setEditing(null); }}
          onSaved={() => { setCreating(false); setEditing(null); load(); }}
        />
      )}
      {preview && (
        <div className="fixed inset-0 z-10 grid place-items-center bg-ink/40 p-4" onClick={() => setPreview(null)}>
          <div className="panel max-h-[90vh] w-full max-w-md overflow-auto p-6" onClick={(event) => event.stopPropagation()}>
            <p className="text-xs uppercase tracking-wide text-ink/50">WhatsApp preview</p>
            <h2 className="mt-1 font-display text-3xl">{preview.title}</h2>
            <div className="mt-4 space-y-3">
              {preview.data.messages.map((message, index) => (
                <div key={index} className="rounded-2xl bg-paper p-4 text-sm">
                  <p className="whitespace-pre-wrap">{message.body}</p>
                  {message.options.length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-2">
                      {message.options.map((option) => (
                        <span key={option} className="rounded-full border border-line bg-white px-3 py-1 text-xs">{option}</span>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
            <button className="secondary mt-4" type="button" onClick={() => setPreview(null)}>Close</button>
          </div>
        </div>
      )}
    </div>
  );
}

function FaqTester() {
  const [text, setText] = useState("");
  const [result, setResult] = useState<FaqTestResult | null>(null);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!text.trim()) {
      setError("Type a question to test.");
      return;
    }
    setPending(true);
    setError("");
    try {
      setResult(await api<FaqTestResult>("/api/faqs/test", { method: "POST", body: JSON.stringify({ text }) }));
    } catch (err) {
      setResult(null);
      setError(err instanceof Error ? err.message : "Could not test that question");
    } finally {
      setPending(false);
    }
  }

  const outcome = !result
    ? ""
    : result.would_send
      ? `Would send the approved answer for “${result.faq_question}”.`
      : result.match_reason === "awaiting_approval"
        ? "Would not send an answer. The clinic still needs to approve this."
        : result.match_kind === "clarify"
          ? "Would ask which saved question is closest, without guessing an answer."
          : "Would not send an approved FAQ answer.";

  return (
    <form className="mb-5 max-w-3xl rounded-xl border border-line bg-white p-4" onSubmit={onSubmit}>
      <h2 className="font-medium">Test a patient question</h2>
      <p className="mt-1 text-sm text-ink/70">Checks the saved answers only. Nothing is sent on WhatsApp.</p>
      <div className="mt-3 flex gap-2">
        <input
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder="How long does swelling last after a nose job?"
          aria-label="Question to test"
        />
        <button className="primary" type="submit" disabled={pending} aria-busy={pending}>
          {pending ? "Testing…" : "Test"}
        </button>
      </div>
      {error && <p className="mt-2 text-sm text-clay">{error}</p>}
      {result && (
        <div className="mt-3 space-y-2 text-sm">
          <p>{outcome}</p>
          {result.messages.map((message, index) => (
            <div key={index} className="rounded-2xl bg-paper p-3">
              <p className="whitespace-pre-wrap">{message.body}</p>
              {message.options.length > 0 && (
                <p className="mt-2 text-xs text-ink/60">{message.options.join(" · ")}</p>
              )}
            </div>
          ))}
        </div>
      )}
    </form>
  );
}

function FaqForm({
  initial,
  choices,
  onClose,
  onSaved,
}: {
  initial: FaqItem | null;
  choices: FaqItem[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const [form, setForm] = useState({
    ...emptyForm,
    category: initial?.category ?? "rhinoplasty",
    question: initial?.question ?? "",
    short_label: initial?.short_label ?? "",
    summary: initial?.summary ?? "",
    read_more: initial?.read_more ?? "",
    answer: initial?.answer ?? "",
    verification_resolved: initial?.verification_resolved ?? false,
    keywords: initial?.keywords.join(", ") ?? "",
    follow_up_slugs: initial?.follow_up_slugs ?? [],
    active: initial?.active ?? true,
    approved: initial ? initial.answer_status === "approved" : false,
  });
  const [error, setError] = useState("");
  const [questionError, setQuestionError] = useState("");
  const [saving, setSaving] = useState(false);
  const lock = useRef(false);
  const hasSections = form.summary.trim().length > 0 || form.read_more.trim().length > 0;
  const hasAnswer = hasSections || form.answer.trim().length > 0;
  const verificationPending = Boolean(initial?.verification_required) && !form.verification_resolved;
  const approved = form.approved && hasAnswer && !verificationPending;

  function toggleFollowUp(slug: string) {
    setForm((current) => ({
      ...current,
      follow_up_slugs: current.follow_up_slugs.includes(slug)
        ? current.follow_up_slugs.filter((item) => item !== slug)
        : [...current.follow_up_slugs, slug],
    }));
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (lock.current) return;
    if (!form.question.trim()) {
      setQuestionError("Enter the question patients will see.");
      return;
    }
    setQuestionError("");
    setError("");
    lock.current = true;
    setSaving(true);
    const payload = {
      category: form.category,
      question: form.question,
      short_label: form.short_label,
      summary: form.summary,
      read_more: form.read_more,
      answer: hasSections ? "" : form.answer,
      verification_resolved: form.verification_resolved,
      keywords: form.keywords.split(",").map((item) => item.trim()).filter(Boolean),
      follow_up_slugs: form.follow_up_slugs,
      active: form.active,
      approved,
    };
    try {
      if (initial) {
        await api(`/api/faqs/${initial.id}`, { method: "PATCH", body: JSON.stringify(payload) });
      } else {
        await api("/api/faqs", { method: "POST", body: JSON.stringify(payload) });
      }
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save");
      lock.current = false;
      setSaving(false);
    }
  }

  const outcome = !hasAnswer
    ? "Saved as Needs answer. Patients will not see this question."
    : !approved
      ? "Saved as Needs review. Patients will not see this question until it is approved."
      : !form.active
        ? "Approved, but inactive. Patients will not see this question."
        : "Patients will see this question and receive this exact answer on WhatsApp.";

  return (
    <div className="fixed inset-0 z-10 grid place-items-center bg-ink/40 p-4" onClick={() => { if (!saving) onClose(); }}>
      <form className="panel max-h-[90vh] w-full max-w-2xl space-y-4 overflow-auto p-6" onClick={(event) => event.stopPropagation()} noValidate onSubmit={onSubmit}>
        <h2 className="font-display text-3xl">{initial ? "Edit FAQ" : "Add FAQ"}</h2>
        {error && <p className="text-clay" role="alert">{error}</p>}
        <label className="block text-sm font-medium">
          Question
          <input className="mt-1 font-normal" value={form.question} aria-invalid={Boolean(questionError)} onChange={(event) => { setForm({ ...form, question: event.target.value }); setQuestionError(""); }} />
          {questionError && <p className="mt-1 text-xs font-normal text-clay">{questionError}</p>}
        </label>
        <label className="block text-sm font-medium">
          Summary
          <textarea className="mt-1 min-h-20 font-normal" value={form.summary} onChange={(event) => setForm({ ...form, summary: event.target.value })} />
        </label>
        <label className="block text-sm font-medium">
          Read more
          <textarea className="mt-1 min-h-32 font-normal" value={form.read_more} onChange={(event) => setForm({ ...form, read_more: event.target.value })} />
        </label>
        {!hasSections && (
          <label className="block text-sm font-medium">
            Existing answer
            <span className="ml-2 font-normal text-ink/60">Kept as one block until summary and read more are saved</span>
            <textarea className="mt-1 min-h-32 font-normal" value={form.answer} onChange={(event) => setForm({ ...form, answer: event.target.value })} />
          </label>
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block text-sm font-medium">
            Category
            <select className="mt-1 font-normal" value={form.category} onChange={(event) => setForm({ ...form, category: event.target.value })}>
              {FAQ_CATEGORIES.map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
          </label>
          <label className="block text-sm font-medium">
            Short button name
            <input className="mt-1 font-normal" maxLength={24} value={form.short_label} onChange={(event) => setForm({ ...form, short_label: event.target.value })} placeholder="Up to 24 characters" />
          </label>
        </div>
        <label className="block text-sm font-medium">
          Words patients might use
          <input className="mt-1 font-normal" value={form.keywords} onChange={(event) => setForm({ ...form, keywords: event.target.value })} placeholder="clinic address, directions, location" />
        </label>
        <fieldset>
          <legend className="text-sm font-medium">Related questions</legend>
          <p className="text-xs text-ink/60">Offered after this answer. Questions that are not shown on WhatsApp are skipped automatically.</p>
          <div className="mt-2 max-h-36 space-y-1 overflow-auto">
            {choices.filter((choice) => choice.id !== initial?.id).map((choice) => (
              <label key={choice.id} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  className="h-4 w-4"
                  checked={form.follow_up_slugs.includes(choice.slug)}
                  onChange={() => toggleFollowUp(choice.slug)}
                />
                {choice.question}
                <span className="text-ink/50">{labelFor(FAQ_CATEGORIES, choice.category)}</span>
                {!choice.shown_to_patients && <span className="text-xs text-amber-800">not shown yet</span>}
              </label>
            ))}
          </div>
        </fieldset>
        <div className="space-y-2 rounded-xl bg-paper p-4">
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" className="h-4 w-4" checked={form.active} onChange={(event) => setForm({ ...form, active: event.target.checked })} />
            Active
          </label>
          {initial?.verification_required && (
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" className="h-4 w-4" checked={form.verification_resolved} onChange={(event) => setForm({ ...form, verification_resolved: event.target.checked, approved: event.target.checked ? form.approved : false })} />
              Clinic verification complete
            </label>
          )}
          <label className={`flex items-center gap-2 text-sm ${hasAnswer && !verificationPending ? "" : "text-ink/40"}`}>
            <input
              type="checkbox"
              className="h-4 w-4"
              checked={approved}
              disabled={!hasAnswer || verificationPending}
              onChange={(event) => setForm({ ...form, approved: event.target.checked })}
            />
            Reviewed and approved for patients
            {verificationPending && <span className="text-xs">(verification is still required)</span>}
            {!hasAnswer && <span className="text-xs">(write an answer first)</span>}
          </label>
          <p className="text-xs text-ink/70">{outcome}</p>
        </div>
        <div className="flex gap-2">
          <button className="primary" type="submit" disabled={saving} aria-busy={saving}>{saving ? "Saving…" : "Save answer"}</button>
          <button className="secondary" type="button" onClick={onClose} disabled={saving}>Cancel</button>
        </div>
      </form>
    </div>
  );
}

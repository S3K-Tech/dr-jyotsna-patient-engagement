import { FormEvent, useEffect, useMemo, useState } from "react";
import { PageHeader } from "../components/Layout";
import { api } from "../services/api";
import { FAQ_CATEGORIES, labelFor, type FaqItem, type FaqPreview } from "../types";

const emptyForm = {
  category: "rhinoplasty",
  question: "",
  short_label: "",
  answer: "",
  keywords: "",
  follow_up_slugs: [] as string[],
  active: true,
};

export function FaqPage() {
  const [items, setItems] = useState<FaqItem[]>([]);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState<FaqItem | null>(null);
  const [creating, setCreating] = useState(false);
  const [preview, setPreview] = useState<{ question: string; data: FaqPreview } | null>(null);

  function load() {
    api<FaqItem[]>("/api/faqs").then(setItems).catch((err: Error) => setError(err.message));
  }

  useEffect(() => {
    load();
  }, []);

  const grouped = useMemo(() => {
    return FAQ_CATEGORIES.map(([value, label]) => ({
      value,
      label,
      items: items.filter((item) => item.category === value),
    })).filter((group) => group.items.length > 0);
  }, [items]);

  async function move(group: FaqItem[], index: number, direction: -1 | 1) {
    const next = index + direction;
    if (next < 0 || next >= group.length) return;
    const ids = group.map((item) => item.id);
    const swapped = [...ids];
    [swapped[index], swapped[next]] = [swapped[next], swapped[index]];
    setError("");
    try {
      const updated = await api<FaqItem[]>("/api/faqs/reorder", {
        method: "POST",
        body: JSON.stringify({ ids: swapped }),
      });
      setItems(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reorder");
    }
  }

  async function toggleActive(item: FaqItem) {
    setError("");
    try {
      await api(`/api/faqs/${item.id}`, {
        method: "PATCH",
        body: JSON.stringify({ active: !item.active }),
      });
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update");
    }
  }

  async function remove(item: FaqItem) {
    if (!window.confirm(`Delete “${item.question}”? Patients will no longer receive this answer.`)) return;
    setError("");
    try {
      await api(`/api/faqs/${item.id}`, { method: "DELETE" });
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not delete");
    }
  }

  async function openPreview(item: FaqItem) {
    setError("");
    try {
      const data = await api<FaqPreview>(`/api/faqs/${item.id}/preview`);
      setPreview({ question: item.question, data });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not preview");
    }
  }

  return (
    <div>
      <PageHeader
        title="FAQ management"
        action={
          <button className="primary" type="button" onClick={() => { setCreating(true); setEditing(null); }}>
            Add FAQ
          </button>
        }
      />
      <p className="mb-4 max-w-2xl rounded-xl bg-amber-100 px-4 py-3 text-sm text-amber-950">
        Starter answers are placeholders. Review and edit them before patients rely on them. The WhatsApp assistant sends only these saved answers.
      </p>
      {error && <p className="mb-4 text-clay">{error}</p>}
      <div className="space-y-6">
        {grouped.map((group) => (
          <section key={group.value} className="panel overflow-hidden">
            <h2 className="border-b border-line px-5 py-4 font-display text-2xl">{group.label}</h2>
            <div className="divide-y divide-line">
              {group.items.map((item, index) => (
                <article key={item.id} className="px-5 py-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <h3 className="font-medium">{item.question}</h3>
                      <p className="mt-1 text-sm text-ink/70">{item.answer}</p>
                      <p className="mt-2 text-xs text-ink/50">
                        Button name: {item.short_label || item.question}
                        {item.keywords.length > 0 ? ` · Words: ${item.keywords.join(", ")}` : ""}
                      </p>
                      <div className="mt-2 flex flex-wrap gap-2 text-xs">
                        {item.needs_review && (
                          <span className="rounded-full bg-amber-100 px-2 py-1 text-amber-950">Needs review</span>
                        )}
                        <span className={`rounded-full px-2 py-1 ${item.active ? "bg-emerald-100 text-emerald-900" : "bg-stone-200 text-stone-700"}`}>
                          {item.active ? "Shown to patients" : "Turned off"}
                        </span>
                      </div>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <button className="secondary" type="button" onClick={() => move(group.items, index, -1)} disabled={index === 0}>
                        Up
                      </button>
                      <button className="secondary" type="button" onClick={() => move(group.items, index, 1)} disabled={index === group.items.length - 1}>
                        Down
                      </button>
                      <button className="secondary" type="button" onClick={() => openPreview(item)}>Preview</button>
                      <button className="secondary" type="button" onClick={() => { setEditing(item); setCreating(false); }}>Edit</button>
                      <button className="secondary" type="button" onClick={() => toggleActive(item)}>
                        {item.active ? "Turn off" : "Turn on"}
                      </button>
                      <button className="secondary" type="button" onClick={() => remove(item)}>Delete</button>
                    </div>
                  </div>
                </article>
              ))}
            </div>
          </section>
        ))}
        {items.length === 0 && <p className="text-ink/60">No saved answers yet.</p>}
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
            <h2 className="mt-1 font-display text-3xl">{preview.question}</h2>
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
    answer: initial?.answer ?? "",
    keywords: initial?.keywords.join(", ") ?? "",
    follow_up_slugs: initial?.follow_up_slugs ?? [],
    active: initial?.active ?? true,
  });
  const [error, setError] = useState("");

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
    setError("");
    const payload = {
      category: form.category,
      question: form.question,
      short_label: form.short_label,
      answer: form.answer,
      keywords: form.keywords.split(",").map((item) => item.trim()).filter(Boolean),
      follow_up_slugs: form.follow_up_slugs,
      active: form.active,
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
    }
  }

  return (
    <div className="fixed inset-0 z-10 grid place-items-center bg-ink/40 p-4" onClick={onClose}>
      <form className="panel max-h-[90vh] w-full max-w-xl space-y-3 overflow-auto p-6" onClick={(event) => event.stopPropagation()} onSubmit={onSubmit}>
        <h2 className="font-display text-3xl">{initial ? "Edit FAQ" : "Add FAQ"}</h2>
        <p className="text-sm text-ink/70">Saving replaces the starter flag. Patients will receive this wording as written.</p>
        {error && <p className="text-clay">{error}</p>}
        <label className="block text-sm">
          Category
          <select className="mt-1" value={form.category} onChange={(event) => setForm({ ...form, category: event.target.value })}>
            {FAQ_CATEGORIES.map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
        </label>
        <label className="block text-sm">
          Question
          <input className="mt-1" value={form.question} onChange={(event) => setForm({ ...form, question: event.target.value })} required />
        </label>
        <label className="block text-sm">
          Short button name
          <input className="mt-1" maxLength={24} value={form.short_label} onChange={(event) => setForm({ ...form, short_label: event.target.value })} placeholder="Shown on WhatsApp, up to 24 characters" />
        </label>
        <label className="block text-sm">
          Answer
          <textarea className="mt-1 min-h-32" value={form.answer} onChange={(event) => setForm({ ...form, answer: event.target.value })} required />
        </label>
        <label className="block text-sm">
          Words patients might use
          <input className="mt-1" value={form.keywords} onChange={(event) => setForm({ ...form, keywords: event.target.value })} placeholder="nose surgery, nose job" />
        </label>
        <fieldset>
          <legend className="text-sm">Related questions</legend>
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
              </label>
            ))}
          </div>
        </fieldset>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" className="h-4 w-4" checked={form.active} onChange={(event) => setForm({ ...form, active: event.target.checked })} />
          Show this answer to patients
        </label>
        <div className="flex gap-2">
          <button className="primary" type="submit">Save</button>
          <button className="secondary" type="button" onClick={onClose}>Cancel</button>
        </div>
      </form>
    </div>
  );
}

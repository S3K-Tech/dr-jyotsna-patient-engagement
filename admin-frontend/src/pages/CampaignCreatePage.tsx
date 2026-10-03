import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { PageHeader } from "../components/Layout";
import { api } from "../services/api";
import { AUDIENCES, CATEGORIES, labelFor, type ContentItem, type TemplateItem } from "../types";

const steps = ["Name", "Content", "Template", "Audience", "Preview", "Send"];

export function CampaignCreatePage() {
  const navigate = useNavigate();
  const [step, setStep] = useState(0);
  const [name, setName] = useState("");
  const [contentId, setContentId] = useState("");
  const [templateId, setTemplateId] = useState("");
  const [audience, setAudience] = useState("all_opted_in");
  const [content, setContent] = useState<ContentItem[]>([]);
  const [templates, setTemplates] = useState<TemplateItem[]>([]);
  const [eligible, setEligible] = useState<number | null>(null);
  const [whenAt, setWhenAt] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<ContentItem[]>("/api/content").then(setContent).catch((err: Error) => setError(err.message));
    api<TemplateItem[]>("/api/templates").then(setTemplates).catch((err: Error) => setError(err.message));
  }, []);

  useEffect(() => {
    api<{ eligible_patients: number }>(`/api/campaigns/audience-preview?audience_type=${audience}`)
      .then((result) => setEligible(result.eligible_patients))
      .catch(() => setEligible(null));
  }, [audience]);

  const approved = templates.filter((item) => item.status === "approved");
  const selectedContent = content.find((item) => item.id === contentId);
  const selectedTemplate = templates.find((item) => item.id === templateId);

  async function submit(mode: "now" | "schedule") {
    setBusy(true);
    setError("");
    try {
      const campaign = await api<{ id: string }>("/api/campaigns", {
        method: "POST",
        body: JSON.stringify({
          name,
          content_id: contentId || null,
          whatsapp_template_id: templateId,
          audience_type: audience,
        }),
      });
      if (mode === "now") {
        await api(`/api/campaigns/${campaign.id}/send`, { method: "POST" });
      } else {
        await api(`/api/campaigns/${campaign.id}/schedule`, {
          method: "POST",
          body: JSON.stringify({ scheduled_at: new Date(whenAt).toISOString() }),
        });
      }
      navigate(`/campaigns/${campaign.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the campaign");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader title="New campaign" />
      <ol className="mb-6 flex flex-wrap gap-2 text-sm">
        {steps.map((label, index) => (
          <li key={label} className={`rounded-full px-3 py-1 ${index === step ? "bg-tide text-white" : "bg-white"}`}>
            {index + 1}. {label}
          </li>
        ))}
      </ol>
      {error && <p className="mb-4 text-clay">{error}</p>}
      <section className="panel space-y-4 p-6">
        {step === 0 && (
          <label className="block">
            Campaign name
            <input className="mt-1" value={name} onChange={(event) => setName(event.target.value)} />
          </label>
        )}
        {step === 1 && (
          <div className="space-y-2">
            <label className="flex gap-2 text-sm"><input className="w-auto" type="radio" checked={contentId === ""} onChange={() => setContentId("")} /> No media attachment</label>
            {content.map((item) => (
              <label key={item.id} className="flex gap-2 text-sm">
                <input className="w-auto" type="radio" checked={contentId === item.id} onChange={() => setContentId(item.id)} />
                {item.title} · {labelFor(CATEGORIES, item.category)}
              </label>
            ))}
          </div>
        )}
        {step === 2 && (
          <div className="space-y-2">
            {approved.length === 0 && <p className="text-sm">No approved templates yet. Sync them from Meta on the Templates page, or register one that Business Manager has already approved.</p>}
            {approved.map((item) => (
              <label key={item.id} className="block rounded-xl border border-line p-3 text-sm">
                <span className="flex gap-2">
                  <input className="w-auto" type="radio" checked={templateId === item.id} onChange={() => setTemplateId(item.id)} />
                  <span>
                    <strong>{item.name}</strong> · {item.language} · {item.meta_template_id || "no Meta id"}
                    <span className="mt-1 block text-ink/70">{item.body_preview}</span>
                  </span>
                </span>
              </label>
            ))}
          </div>
        )}
        {step === 3 && (
          <div className="space-y-2">
            {AUDIENCES.map(([value, label]) => (
              <label key={value} className="flex gap-2 text-sm">
                <input className="w-auto" type="radio" checked={audience === value} onChange={() => setAudience(value)} />
                {label}
              </label>
            ))}
            <p className="text-sm text-ink/70">Eligible opted-in patients: {eligible ?? "…"}</p>
          </div>
        )}
        {step === 4 && (
          <div className="space-y-2 text-sm">
            <p><strong>Name.</strong> {name}</p>
            <p><strong>Content.</strong> {selectedContent?.title || "No attachment"}</p>
            <p><strong>Template.</strong> {selectedTemplate ? `${selectedTemplate.name} (${selectedTemplate.language})` : "None selected"}</p>
            <p><strong>Audience.</strong> {labelFor(AUDIENCES, audience)} · {eligible ?? 0} eligible</p>
            <p className="text-ink/70">Only patients with an active WhatsApp opt-in are included. Opted-out patients are left out even if they match the audience.</p>
          </div>
        )}
        {step === 5 && (
          <div className="space-y-3">
            <button className="primary" disabled={busy} type="button" onClick={() => submit("now")}>Send now</button>
            <div className="flex flex-wrap items-center gap-2">
              <input className="max-w-xs" type="datetime-local" value={whenAt} onChange={(event) => setWhenAt(event.target.value)} />
              <button className="secondary" disabled={busy || !whenAt} type="button" onClick={() => submit("schedule")}>Schedule</button>
            </div>
          </div>
        )}
        <div className="flex gap-2">
          {step > 0 && <button className="secondary" type="button" onClick={() => setStep((value) => value - 1)}>Back</button>}
          {step < 5 && (
            <button
              className="primary"
              type="button"
              disabled={(step === 0 && !name.trim()) || (step === 2 && !templateId)}
              onClick={() => setStep((value) => value + 1)}
            >
              Continue
            </button>
          )}
        </div>
      </section>
    </div>
  );
}

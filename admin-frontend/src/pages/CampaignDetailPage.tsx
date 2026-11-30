import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { PageHeader, StatusBadge, percent } from "../components/Layout";
import { useAuth } from "../hooks/useAuth";
import { can } from "../lib/access";
import { api } from "../services/api";
import { CAMPAIGN_TYPE_LABELS, type Campaign } from "../types";

const STATUS_LABELS: Record<string, string> = {
  draft: "Draft",
  scheduled: "Scheduled",
  sending: "Sending",
  sent: "Sent to WhatsApp",
  failed: "Failed",
  cancelled: "Cancelled",
};

function campaignStatusLabel(campaign: Campaign): string {
  if (campaign.status !== "sent") return STATUS_LABELS[campaign.status] ?? campaign.status;
  const confirmed = campaign.delivered ?? 0;
  if (confirmed === 0 && ((campaign.awaiting_delivery ?? 0) > 0 || (campaign.unknown ?? 0) > 0)) {
    return "Awaiting delivery confirmation";
  }
  return STATUS_LABELS.sent;
}

const CANCELLABLE = new Set(["draft", "scheduled", "sending", "failed"]);

export function CampaignDetailPage() {
  const { admin } = useAuth();
  const { id } = useParams();
  const [campaign, setCampaign] = useState<Campaign | null>(null);
  const [error, setError] = useState("");
  const [cancelling, setCancelling] = useState(false);

  useEffect(() => {
    let stopped = false;
    api<Campaign>(`/api/campaigns/${id}`)
      .then((row) => {
        if (!stopped) setCampaign(row);
      })
      .catch((err: Error) => {
        if (!stopped) setError(err.message);
      });
    const timer = window.setInterval(() => {
      api<Campaign>(`/api/campaigns/${id}`)
        .then((row) => {
          if (!stopped) setCampaign(row);
        })
        .catch(() => undefined);
    }, 5000);
    return () => {
      stopped = true;
      window.clearInterval(timer);
    };
  }, [id]);

  async function cancel() {
    if (!campaign || cancelling) return;
    const note =
      campaign.status === "sending"
        ? "Stop sending to anyone who has not been sent this message yet? Messages already sent stay sent."
        : "Cancel this campaign?";
    if (!window.confirm(note)) return;
    setCancelling(true);
    setError("");
    try {
      const updated = await api<Campaign>(`/api/campaigns/${campaign.id}/cancel`, { method: "POST" });
      setCampaign(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not cancel the campaign");
    } finally {
      setCancelling(false);
    }
  }

  if (!campaign) {
    return <p>{error || "Loading campaign…"}</p>;
  }

  const stats = [
    ["Recipients", campaign.total_recipients ?? 0],
    ["Queued", campaign.queued ?? campaign.pending ?? 0],
    ["Sending", campaign.sending ?? 0],
    ["Accepted by WhatsApp", campaign.sent ?? 0],
    ["Awaiting delivery confirmation", campaign.awaiting_delivery ?? 0],
    ["Delivered", campaign.delivered ?? 0],
    ["Read", campaign.read ?? 0],
    ["Failed", campaign.failed ?? 0],
    ["Unknown", campaign.unknown ?? 0],
  ];

  return (
    <div>
      <PageHeader
        title={campaign.name}
        action={
          <span className="flex items-center gap-3">
            {can(admin, "campaigns.cancel") && CANCELLABLE.has(campaign.status) && (
              <button type="button" className="secondary" disabled={cancelling} onClick={cancel}>
                {cancelling ? "Cancelling…" : campaign.status === "draft" ? "Cancel draft" : "Cancel campaign"}
              </button>
            )}
            <StatusBadge value={campaignStatusLabel(campaign)} />
          </span>
        }
      />
      <p className="mb-2 text-sm text-ink/70">{CAMPAIGN_TYPE_LABELS[campaign.campaign_type] ?? "Campaign"}</p>
      {campaign.message_text && (
        <p className="mb-4 max-w-2xl rounded-xl bg-white/70 px-4 py-3 text-sm text-ink/80">“{campaign.message_text}”</p>
      )}
      {error && <p className="mb-4 text-clay">{error}</p>}
      {campaign.failure_reason && <p className="mb-4 text-clay">{campaign.failure_reason}</p>}
      <div className="grid gap-4 sm:grid-cols-3">
        {stats.map(([label, value]) => (
          <article key={String(label)} className="panel p-4">
            <p className="text-sm text-ink/60">{label}</p>
            <p className="font-display text-3xl">{value}</p>
          </article>
        ))}
      </div>
      {(campaign.excluded ?? 0) > 0 && (
        <p className="mt-4 text-sm text-ink/70">{campaign.excluded} recipients were excluded before a message was sent.</p>
      )}
      <p className="mt-4 text-sm text-ink/70">
        Delivery {percent(campaign.delivery_rate)} · Read {percent(campaign.read_rate)}. Accepted by WhatsApp means Meta returned a message id. Awaiting delivery confirmation means no delivery webhook has arrived yet. Delivered and Read change only when Meta sends those webhooks.
      </p>
      {(campaign.recipients?.length ?? 0) > 0 && (
        <div className="mt-6 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="text-ink/60">
                <th className="py-2 pr-3 font-medium">Recipient</th>
                <th className="py-2 pr-3 font-medium">Status</th>
                <th className="py-2 pr-3 font-medium">Message id</th>
                <th className="py-2 font-medium">Detail</th>
              </tr>
            </thead>
            <tbody>
              {campaign.recipients?.map((row) => (
                <tr key={row.patient_id} className="border-t border-stone-200">
                  <td className="py-2 pr-3">{row.patient_name}</td>
                  <td className="py-2 pr-3">{row.status_label}</td>
                  <td className="py-2 pr-3">{row.has_whatsapp_message_id ? "Stored" : "Missing"}</td>
                  <td className="py-2 text-ink/70">{row.error_message || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

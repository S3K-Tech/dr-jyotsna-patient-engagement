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
  sent: "Completed",
  failed: "Failed",
  cancelled: "Cancelled",
};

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
    ["Pending", campaign.pending ?? 0],
    ["Sent", campaign.sent ?? 0],
    ["Delivered", campaign.delivered ?? 0],
    ["Failed", campaign.failed ?? 0],
    ["Replies", campaign.replies ?? 0],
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
            <StatusBadge value={STATUS_LABELS[campaign.status] ?? campaign.status} />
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
        Delivery {percent(campaign.delivery_rate)} · Read {percent(campaign.read_rate)}. Delivered counts messages WhatsApp confirmed as delivered. Sent means the API accepted the message.
      </p>
    </div>
  );
}

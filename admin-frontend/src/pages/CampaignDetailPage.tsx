import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { PageHeader, StatusBadge, percent } from "../components/Layout";
import { api } from "../services/api";
import { CAMPAIGN_TYPE_LABELS, type Campaign } from "../types";

export function CampaignDetailPage() {
  const { id } = useParams();
  const [campaign, setCampaign] = useState<Campaign | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Campaign>(`/api/campaigns/${id}`).then(setCampaign).catch((err: Error) => setError(err.message));
    const timer = window.setInterval(() => {
      api<Campaign>(`/api/campaigns/${id}`).then(setCampaign).catch(() => undefined);
    }, 5000);
    return () => window.clearInterval(timer);
  }, [id]);

  if (!campaign) {
    return <p>{error || "Loading campaign…"}</p>;
  }

  const stats = [
    ["Recipients", campaign.total_recipients ?? 0],
    ["Sent", campaign.sent ?? 0],
    ["Delivered", campaign.delivered ?? 0],
    ["Read", campaign.read ?? 0],
    ["Failed", campaign.failed ?? 0],
    ["Replies", campaign.replies ?? 0],
  ];

  return (
    <div>
      <PageHeader title={campaign.name} action={<StatusBadge value={campaign.status} />} />
      <p className="mb-2 text-sm text-ink/70">{CAMPAIGN_TYPE_LABELS[campaign.campaign_type] ?? "Campaign"}</p>
      {campaign.message_text && (
        <p className="mb-4 max-w-2xl rounded-xl bg-white/70 px-4 py-3 text-sm text-ink/80">“{campaign.message_text}”</p>
      )}
      {campaign.failure_reason && <p className="mb-4 text-clay">{campaign.failure_reason}</p>}
      <div className="grid gap-4 sm:grid-cols-3">
        {stats.map(([label, value]) => (
          <article key={String(label)} className="panel p-4">
            <p className="text-sm text-ink/60">{label}</p>
            <p className="font-display text-3xl">{value}</p>
          </article>
        ))}
      </div>
      <p className="mt-4 text-sm text-ink/70">
        Delivery {percent(campaign.delivery_rate)} · Read {percent(campaign.read_rate)}
      </p>
    </div>
  );
}

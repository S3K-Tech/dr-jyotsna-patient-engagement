import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { LoadingBlock, PageHeader, StatusBadge, percent, when } from "../components/Layout";
import { useAuth } from "../hooks/useAuth";
import { can } from "../lib/access";
import { DailyOverview } from "./ConversationsPage";
import { api } from "../services/api";
import type { ConversationOverview, Overview } from "../types";

export function DashboardPage() {
  const { admin } = useAuth();
  const navigate = useNavigate();
  const [data, setData] = useState<Overview | null>(null);
  const [inbox, setInbox] = useState<ConversationOverview | null>(null);
  const [error, setError] = useState("");
  const showInbox = can(admin, "conversations.view");

  useEffect(() => {
    api<Overview>("/api/analytics/overview").then(setData).catch((err: Error) => setError(err.message));
  }, []);

  useEffect(() => {
    if (!showInbox) return;
    api<ConversationOverview>("/api/conversations/overview").then(setInbox).catch(() => setInbox(null));
  }, [showInbox]);

  const cards = data
    ? [
        ["Patients", String(data.total_patients)],
        ["WhatsApp opt-ins", String(data.whatsapp_opt_ins)],
        ["Active campaigns", String(data.active_campaigns)],
        ["Messages sent", String(data.messages_sent)],
        ["Delivery rate", percent(data.delivery_rate)],
        ["Read rate", percent(data.read_rate)],
      ]
    : [];

  return (
    <div>
      <PageHeader
        title="Desk"
        action={can(admin, "campaigns.create") ? <Link className="primary inline-block" to="/campaigns/new">New campaign</Link> : undefined}
      />
      {error && <p className="mb-4 text-clay">{error}</p>}
      {!data && !error && <LoadingBlock label="Loading…" />}
      {data && (
      <>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {cards.map(([label, value]) => (
          <article key={label} className="panel p-5">
            <p className="text-sm text-ink/60">{label}</p>
            <p className="mt-2 font-display text-4xl">{value}</p>
          </article>
        ))}
      </div>
      {showInbox && inbox && (
        <section className="mt-6">
          <div className="mb-3 flex items-end justify-between">
            <h2 className="font-display text-2xl">Today’s WhatsApp</h2>
            <Link className="text-sm underline" to="/conversations">Open conversations</Link>
          </div>
          <DailyOverview overview={inbox} loading={false} onOpen={(id) => navigate(`/conversations/${id}`)} />
        </section>
      )}
      <section className="panel mt-6 overflow-hidden">
        <h2 className="border-b border-line px-5 py-4 font-display text-2xl">Recent campaigns</h2>
        <table className="w-full text-left text-sm">
          <thead className="text-ink/60">
            <tr>
              <th className="px-5 py-3">Name</th>
              <th>Status</th>
              <th>Sent</th>
              <th>Read</th>
              <th>Created</th>
            </tr>
          </thead>
          <tbody>
            {(data?.recent_campaigns ?? []).map((campaign) => (
              <tr key={campaign.id} className="border-t border-line">
                <td className="px-5 py-3">
                  <Link className="underline" to={`/campaigns/${campaign.id}`}>{campaign.name}</Link>
                </td>
                <td><StatusBadge value={campaign.status} /></td>
                <td>{campaign.sent ?? 0}</td>
                <td>{campaign.read ?? 0}</td>
                <td>{when(campaign.created_at)}</td>
              </tr>
            ))}
            {data.recent_campaigns.length === 0 && (
              <tr><td className="px-5 py-6 text-ink/60" colSpan={5}>No campaigns yet.</td></tr>
            )}
          </tbody>
        </table>
      </section>
      </>
      )}
    </div>
  );
}

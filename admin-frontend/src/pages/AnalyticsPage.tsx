import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { LoadingBlock, PageHeader, percent } from "../components/Layout";
import { api } from "../services/api";
import { AUDIENCES, labelFor, type Overview } from "../types";

export function AnalyticsPage() {
  const [data, setData] = useState<Overview | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Overview>("/api/analytics/overview").then(setData).catch((err: Error) => setError(err.message));
  }, []);

  return (
    <div>
      <PageHeader title="Analytics" />
      {error && <p className="mb-4 text-clay">{error}</p>}
      {!data && !error && <LoadingBlock label="Loading analytics…" />}
      {data && (
      <>
        <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[
            ["Messages sent", String(data.messages_sent)],
            ["Delivery rate", percent(data.delivery_rate)],
            ["Read rate", percent(data.read_rate)],
            ["Replies", String(data.replies)],
          ].map(([label, value]) => (
            <article key={label} className="panel p-4">
              <p className="text-sm text-ink/60">{label}</p>
              <p className="font-display text-3xl">{value}</p>
            </article>
          ))}
        </div>
      <div className="panel overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="text-ink/60">
            <tr>
              <th className="px-4 py-3">Campaign</th>
              <th>Audience</th>
              <th>Sent</th>
              <th>Delivered</th>
              <th>Read</th>
              <th>Failed</th>
              <th>Replies</th>
            </tr>
          </thead>
          <tbody>
            {(data?.campaign_performance ?? []).map((campaign) => (
              <tr key={campaign.id} className="border-t border-line">
                <td className="px-4 py-3"><Link className="underline" to={`/campaigns/${campaign.id}`}>{campaign.name}</Link></td>
                <td>{labelFor(AUDIENCES, campaign.audience_type)}</td>
                <td>{campaign.sent ?? 0}</td>
                <td>{campaign.delivered ?? 0}</td>
                <td>{campaign.read ?? 0}</td>
                <td>{campaign.failed ?? 0}</td>
                <td>{campaign.replies ?? 0}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      </>
      )}
    </div>
  );
}

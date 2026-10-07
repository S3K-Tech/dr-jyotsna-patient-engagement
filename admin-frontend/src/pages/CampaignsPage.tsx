import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { LoadingRow, PageHeader, StatusBadge, when } from "../components/Layout";
import { api } from "../services/api";
import { AUDIENCES, labelFor, type Campaign } from "../types";

export function CampaignsPage() {
  const [items, setItems] = useState<Campaign[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    api<Campaign[]>("/api/campaigns")
      .then(setItems)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div>
      <PageHeader title="Campaigns" action={<Link className="primary inline-block" to="/campaigns/new">Create campaign</Link>} />
      {error && <p className="mb-4 text-clay">{error}</p>}
      <div className="panel overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="text-ink/60">
            <tr>
              <th className="px-4 py-3">Name</th>
              <th>Audience</th>
              <th>Status</th>
              <th>Scheduled</th>
            </tr>
          </thead>
          <tbody>
            {loading && <LoadingRow cols={4} label="Loading campaigns…" />}
            {items.map((campaign) => (
              <tr key={campaign.id} className="border-t border-line">
                <td className="px-4 py-3"><Link className="underline" to={`/campaigns/${campaign.id}`}>{campaign.name}</Link></td>
                <td>{labelFor(AUDIENCES, campaign.audience_type)}</td>
                <td><StatusBadge value={campaign.status} /></td>
                <td>{when(campaign.scheduled_at)}</td>
              </tr>
            ))}
            {!loading && items.length === 0 && <tr><td className="px-4 py-6 text-ink/60" colSpan={4}>No campaigns yet.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}

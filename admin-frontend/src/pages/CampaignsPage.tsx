import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { LoadingRow, PageHeader, StatusBadge, when } from "../components/Layout";
import { useAuth } from "../hooks/useAuth";
import { can } from "../lib/access";
import {
  CAMPAIGN_STATUSES,
  EMPTY_LIST_STATE,
  clearDraft,
  filterCampaigns,
  listStateFromParams,
  listStateToParams,
  loadDraft,
  type CampaignListState,
} from "../lib/campaignState";
import { api } from "../services/api";
import { AUDIENCES, labelFor, type Campaign } from "../types";

export function CampaignsPage() {
  const { admin } = useAuth();
  const [params, setParams] = useSearchParams();
  const state = listStateFromParams(params);
  const [search, setSearch] = useState(state.q);
  const [items, setItems] = useState<Campaign[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [draft, setDraft] = useState(() => loadDraft(sessionStorage));

  useEffect(() => {
    api<Campaign[]>("/api/campaigns")
      .then(setItems)
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  // Back/forward changes the URL without remounting; keep the search box in step with it.
  useEffect(() => {
    setSearch(state.q);
  }, [state.q]);

  function update(next: Partial<CampaignListState>, replace = false) {
    setParams(listStateToParams({ ...state, ...next }), { replace });
  }

  const { rows, total, page, pages } = filterCampaigns(items, state);
  const filtered = state.q !== "" || state.status !== "";

  return (
    <div>
      <PageHeader
        title="Campaigns"
        action={
          can(admin, "campaigns.create") ? (
            <span className="flex flex-wrap items-center gap-2">
              <Link className="secondary inline-block" to="/content">Media library</Link>
              <Link className="primary inline-block" to="/campaigns/new">{draft ? "New campaign" : "Create campaign"}</Link>
            </span>
          ) : undefined
        }
      />
      {error && <p className="mb-4 text-clay">{error}</p>}
      {draft && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-stone-200 bg-stone-50 px-4 py-3 text-sm">
          <span>You have an unsent campaign draft{draft.campaignName ? `: “${draft.campaignName}”` : ""}.</span>
          <span className="flex gap-3">
            <Link className="underline" to="/campaigns/new">Resume draft</Link>
            <button
              type="button"
              className="underline text-stone-500"
              onClick={() => {
                clearDraft(sessionStorage);
                setDraft(null);
              }}
            >
              Discard
            </button>
          </span>
        </div>
      )}
      <form
        className="mb-4 flex flex-wrap items-center gap-2"
        role="search"
        onSubmit={(event) => {
          event.preventDefault();
          update({ q: search, page: 1 });
        }}
      >
        <input
          className={`max-w-xs ${state.q ? "is-set" : ""}`}
          placeholder="Search campaigns by name"
          aria-label="Search campaigns by name"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          onBlur={() => search.trim() !== state.q && update({ q: search, page: 1 }, true)}
        />
        <select
          className={`max-w-[12rem] ${state.status ? "is-set" : ""}`}
          aria-label="Filter by status"
          value={state.status}
          onChange={(event) => update({ status: event.target.value, page: 1 })}
        >
          <option value="">All statuses</option>
          {CAMPAIGN_STATUSES.map((status) => (
            <option key={status} value={status}>{status.charAt(0).toUpperCase() + status.slice(1)}</option>
          ))}
        </select>
        <button className="secondary" type="submit">Search</button>
        {filtered && (
          <button
            className="secondary"
            type="button"
            onClick={() => {
              setSearch("");
              setParams(listStateToParams(EMPTY_LIST_STATE));
            }}
          >
            Clear filters
          </button>
        )}
      </form>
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
            {rows.map((campaign) => (
              <tr key={campaign.id} className="border-t border-line">
                <td className="px-4 py-3"><Link className="underline" to={`/campaigns/${campaign.id}`}>{campaign.name}</Link></td>
                <td>{labelFor(AUDIENCES, campaign.audience_type)}</td>
                <td><StatusBadge value={campaign.status} /></td>
                <td>{when(campaign.scheduled_at)}</td>
              </tr>
            ))}
            {!loading && rows.length === 0 && (
              <tr><td className="px-4 py-6 text-ink/60" colSpan={4}>{filtered ? "No campaigns match these filters." : "No campaigns yet."}</td></tr>
            )}
          </tbody>
        </table>
      </div>
      {!loading && pages > 1 && (
        <div className="mt-3 flex items-center justify-between text-sm">
          <span className="text-ink/60">Page {page} of {pages} · {total} campaigns</span>
          <span className="flex gap-2">
            <button className="secondary" type="button" disabled={page <= 1} onClick={() => update({ page: page - 1 })}>Previous</button>
            <button className="secondary" type="button" disabled={page >= pages} onClick={() => update({ page: page + 1 })}>Next</button>
          </span>
        </div>
      )}
    </div>
  );
}

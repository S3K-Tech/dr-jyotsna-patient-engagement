import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { LoadingRow, PageHeader } from "../components/Layout";
import {
  feedbackQuery,
  formatAverage,
  ratingCount,
  requestStatusLabel,
  type FeedbackFilters,
  type FeedbackItem,
  type FeedbackList,
  type FeedbackSummary,
} from "../lib/feedback";
import { api, friendlyError } from "../services/api";
import { appointmentTypeLabel, formatVisitDate, formatVisitTime } from "../types";

const EMPTY_FILTERS: FeedbackFilters = { rating: null, dateFrom: "", dateTo: "", unanswered: false };

export function FeedbackPage() {
  const [filters, setFilters] = useState<FeedbackFilters>(EMPTY_FILTERS);
  const [data, setData] = useState<FeedbackList | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const requestId = useRef(0);

  useEffect(() => {
    const id = ++requestId.current;
    setLoading(true);
    setError("");
    api<FeedbackList>(feedbackQuery(filters))
      .then((result) => {
        if (id === requestId.current) setData(result);
      })
      .catch((err: unknown) => {
        if (id === requestId.current) {
          setData(null);
          setError(friendlyError(err, "Feedback could not be loaded. Try again."));
        }
      })
      .finally(() => {
        if (id === requestId.current) setLoading(false);
      });
  }, [filters]);

  return (
    <div>
      <PageHeader title="Feedback" />
      <p className="mb-4 text-sm text-ink/70">
        Requests go out after a completed visit, once the waiting period has passed. Cancelled and missed visits are
        not included.
      </p>
      <FeedbackFiltersBar filters={filters} onChange={setFilters} />
      {error && (
        <p className="mb-4 text-sm text-clay" role="alert">
          {error}
        </p>
      )}
      {data && <FeedbackSummaryPanel summary={data.summary} />}
      <FeedbackTable items={data?.items ?? []} loading={loading} />
    </div>
  );
}

export function FeedbackFiltersBar({
  filters,
  onChange,
}: {
  filters: FeedbackFilters;
  onChange: (filters: FeedbackFilters) => void;
}) {
  return (
    <div className="mb-5 flex flex-wrap items-end gap-3">
      <label className="text-sm">
        <span className="mb-1 block text-ink/60">Rating</span>
        <select
          className="rounded-lg border border-line bg-white px-3 py-2"
          value={filters.rating ?? ""}
          onChange={(event) =>
            onChange({ ...filters, rating: event.target.value ? Number(event.target.value) : null })
          }
        >
          <option value="">All ratings</option>
          {[1, 2, 3, 4, 5].map((rating) => (
            <option key={rating} value={rating}>
              {rating} star{rating === 1 ? "" : "s"}
            </option>
          ))}
        </select>
      </label>
      <label className="text-sm">
        <span className="mb-1 block text-ink/60">From</span>
        <input
          className="rounded-lg border border-line bg-white px-3 py-2"
          type="date"
          value={filters.dateFrom}
          onChange={(event) => onChange({ ...filters, dateFrom: event.target.value })}
        />
      </label>
      <label className="text-sm">
        <span className="mb-1 block text-ink/60">To</span>
        <input
          className="rounded-lg border border-line bg-white px-3 py-2"
          type="date"
          value={filters.dateTo}
          onChange={(event) => onChange({ ...filters, dateTo: event.target.value })}
        />
      </label>
      <label className="flex items-center gap-2 pb-2 text-sm">
        <input
          type="checkbox"
          checked={filters.unanswered}
          onChange={(event) => onChange({ ...filters, unanswered: event.target.checked })}
        />
        Unanswered only
      </label>
    </div>
  );
}

export function FeedbackSummaryPanel({ summary }: { summary: FeedbackSummary }) {
  const max = Math.max(1, ...[1, 2, 3, 4, 5].map((rating) => ratingCount(summary, rating)));
  return (
    <section className="mb-5 grid gap-3 md:grid-cols-3" aria-label="Feedback summary">
      <div className="panel px-4 py-3">
        <p className="text-sm text-ink/60">Total responses</p>
        <p className="font-display text-3xl">{summary.total_responses}</p>
      </div>
      <div className="panel px-4 py-3">
        <p className="text-sm text-ink/60">Average rating</p>
        <p className="font-display text-3xl">{formatAverage(summary.average_rating)}</p>
      </div>
      <div className="panel px-4 py-3">
        <p className="text-sm text-ink/60">Unanswered requests</p>
        <p className="font-display text-3xl">{summary.unanswered}</p>
      </div>
      <div className="panel px-4 py-3 md:col-span-3">
        <p className="mb-2 text-sm text-ink/60">Rating distribution</p>
        <ul className="space-y-1">
          {[5, 4, 3, 2, 1].map((rating) => {
            const count = ratingCount(summary, rating);
            return (
              <li key={rating} className="grid grid-cols-[4.5rem_1fr_2rem] items-center gap-2 text-sm">
                <span>
                  {rating} star{rating === 1 ? "" : "s"}
                </span>
                <span className="h-2 rounded-full bg-paper">
                  <span
                    className="block h-2 rounded-full bg-deep"
                    style={{ width: `${(count / max) * 100}%` }}
                  />
                </span>
                <span className="text-right">{count}</span>
              </li>
            );
          })}
        </ul>
      </div>
    </section>
  );
}

export function FeedbackTable({ items, loading }: { items: FeedbackItem[]; loading: boolean }) {
  return (
    <div className="panel overflow-x-auto" aria-busy={loading}>
      <table className="w-full text-left text-sm">
        <thead className="text-ink/60">
          <tr>
            <th className="px-4 py-3">Patient</th>
            <th className="px-4 py-3">Visit</th>
            <th className="px-4 py-3">Rating</th>
            <th className="px-4 py-3">Comments</th>
            <th className="px-4 py-3">Request</th>
            <th className="px-4 py-3">Delivery</th>
          </tr>
        </thead>
        <tbody>
          {loading && items.length === 0 && <LoadingRow cols={6} label="Loading feedback…" />}
          {items.map((item) => (
            <tr key={item.id} className="border-t border-line align-top">
              <td className="px-4 py-3">
                <Link className="underline" to={`/patients/${item.patient_id}`}>
                  {item.patient_name}
                </Link>
                <div className="text-ink/60">{item.patient_phone}</div>
              </td>
              <td className="px-4 py-3">
                <Link className="underline" to={`/appointments/${item.appointment_id}`}>
                  {formatVisitDate(item.appointment_start)}
                </Link>
                <div className="text-ink/60">
                  {formatVisitTime(item.appointment_start)} · {appointmentTypeLabel(item.appointment_type)}
                </div>
              </td>
              <td className="px-4 py-3">{item.rating ?? "—"}</td>
              <td className="px-4 py-3 max-w-xs">{item.comments || "—"}</td>
              <td className="px-4 py-3">
                {requestStatusLabel(item.request_status)}
                {item.error_message && <div className="mt-1 text-ink/60">{item.error_message}</div>}
              </td>
              <td className="px-4 py-3">{item.delivery_status}</td>
            </tr>
          ))}
          {!loading && items.length === 0 && (
            <tr>
              <td className="px-4 py-6 text-ink/60" colSpan={6}>
                No feedback in this view.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}

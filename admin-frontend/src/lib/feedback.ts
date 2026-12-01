export type FeedbackSummary = {
  total_responses: number;
  average_rating: number | null;
  distribution: Record<string, number>;
  unanswered: number;
};

export type FeedbackItem = {
  id: string;
  appointment_id: string;
  patient_id: string;
  patient_name: string;
  patient_phone: string;
  appointment_type: string;
  custom_type_name?: string;
  appointment_start: string;
  rating: number | null;
  comments: string | null;
  request_status: string;
  delivery_status: string;
  sent_at: string | null;
  submitted_at: string | null;
  scheduled_for: string;
  error_message: string | null;
  created_at: string;
};

export type FeedbackList = {
  items: FeedbackItem[];
  total: number;
  summary: FeedbackSummary;
};

export type FeedbackFilters = {
  rating: number | null;
  dateFrom: string;
  dateTo: string;
  unanswered: boolean;
};

export const REQUEST_STATUS_LABELS: Record<string, string> = {
  scheduled: "Scheduled",
  sending: "Sending",
  sent: "Sent",
  awaiting_comment: "Awaiting comment",
  submitted: "Submitted",
  failed: "Failed",
  not_applicable: "Not applicable",
  suppressed: "Suppressed",
};

export function requestStatusLabel(status: string) {
  return REQUEST_STATUS_LABELS[status] ?? status;
}

export function formatAverage(value: number | null) {
  if (value == null) return "—";
  return value.toFixed(1);
}

export function ratingCount(summary: FeedbackSummary, rating: number) {
  return summary.distribution[String(rating)] ?? 0;
}

export function feedbackQuery(filters: FeedbackFilters) {
  const params = new URLSearchParams({ limit: "50" });
  if (filters.rating) params.set("rating", String(filters.rating));
  if (filters.dateFrom) params.set("date_from", filters.dateFrom);
  if (filters.dateTo) params.set("date_to", filters.dateTo);
  if (filters.unanswered) params.set("unanswered", "true");
  return `/api/feedback?${params.toString()}`;
}

import { describe, expect, it } from "vitest";
import { feedbackQuery, formatAverage, ratingCount, requestStatusLabel, type FeedbackSummary } from "./feedback";

const summary: FeedbackSummary = {
  total_responses: 2,
  average_rating: 4.5,
  distribution: { "1": 0, "2": 0, "3": 0, "4": 1, "5": 1 },
  unanswered: 3,
};

describe("feedback summary helpers", () => {
  it("formats the average and the rating distribution", () => {
    expect(formatAverage(null)).toBe("—");
    expect(formatAverage(4)).toBe("4.0");
    expect(formatAverage(summary.average_rating)).toBe("4.5");
    expect(ratingCount(summary, 5)).toBe(1);
    expect(ratingCount(summary, 1)).toBe(0);
    expect(summary.total_responses).toBe(2);
    expect(summary.unanswered).toBe(3);
  });

  it("labels request states and builds the staff filters", () => {
    expect(requestStatusLabel("awaiting_comment")).toBe("Awaiting comment");
    expect(requestStatusLabel("sent")).toBe("Sent");
    expect(
      feedbackQuery({ rating: 5, dateFrom: "2026-11-01", dateTo: "2026-11-26", unanswered: true }),
    ).toBe("/api/feedback?limit=50&rating=5&date_from=2026-11-01&date_to=2026-11-26&unanswered=true");
    expect(feedbackQuery({ rating: null, dateFrom: "", dateTo: "", unanswered: false })).toBe("/api/feedback?limit=50");
  });
});

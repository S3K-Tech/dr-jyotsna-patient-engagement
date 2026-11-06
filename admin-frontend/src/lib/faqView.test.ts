import { describe, expect, it } from "vitest";
import type { FaqItem } from "../types";
import { faqGroups, matchesFaqFilter } from "./faqView";

function faq(partial: Pick<FaqItem, "id" | "category" | "question" | "answer_status"> & Partial<FaqItem>): FaqItem {
  return {
    slug: partial.id,
    short_label: "",
    summary: partial.summary ?? "Summary",
    read_more: partial.read_more ?? "More detail",
    answer: partial.answer ?? "Summary\n\nMore detail",
    verification_required: false,
    verification_resolved: false,
    keywords: [],
    display_order: 0,
    active: partial.active ?? true,
    follow_up_slugs: [],
    needs_review: partial.answer_status === "needs_review",
    shown_to_patients: partial.shown_to_patients ?? false,
    created_at: "",
    updated_at: "",
    ...partial,
  };
}

const reviewCategories = [
  ...Array.from({ length: 8 }, (_, index) => ["ear", `Ear question ${index + 1}`] as const),
  ...Array.from({ length: 8 }, (_, index) => ["sinus", `Sinus question ${index + 1}`] as const),
  ...Array.from({ length: 8 }, (_, index) => ["allergy", `Allergy question ${index + 1}`] as const),
];

const items = [
  faq({ id: "approved", category: "rhinoplasty", question: "Approved question", answer_status: "approved", shown_to_patients: true, needs_review: false }),
  faq({ id: "draft", category: "costs", question: "Fee still blank", answer_status: "needs_answer", answer: "", summary: "", read_more: "" }),
  faq({ id: "off", category: "clinic", question: "Turned off", answer_status: "approved", active: false, needs_review: false }),
  ...reviewCategories.map(([category, question], index) =>
    faq({ id: `review-${index}`, category, question, answer_status: "needs_review" }),
  ),
];

describe("FAQ management filters", () => {
  it("shows every needs-review FAQ, including ear, sinus, and allergy", () => {
    const groups = faqGroups(items, "needs_review");
    const visible = groups.flatMap((group) => group.items);
    expect(visible).toHaveLength(24);
    expect(visible.map((item) => item.question)).toEqual(reviewCategories.map(([, question]) => question));
    expect(new Set(visible.map((item) => item.category))).toEqual(new Set(["ear", "sinus", "allergy"]));
    expect(groups.map((group) => group.label)).toEqual(["Ear treatments", "Sinus treatments", "Allergy treatments"]);
    for (const item of visible) {
      expect(item.answer_status).toBe("needs_review");
      expect(item.summary).toBeTruthy();
      expect(item.read_more).toBeTruthy();
    }
  });

  it("uses the same condition for the count and the list", () => {
    const counted = items.filter((item) => matchesFaqFilter(item, "needs_review")).length;
    const listed = faqGroups(items, "needs_review").reduce((total, group) => total + group.items.length, 0);
    expect(listed).toBe(counted);
  });

  it("keeps a needs-review FAQ whose category is not in the preset list", () => {
    const extra = faq({ id: "extra", category: "new_topic", question: "Unlisted category", answer_status: "needs_review" });
    const visible = faqGroups([...items, extra], "needs_review").flatMap((group) => group.items);
    expect(visible.map((item) => item.id)).toContain("extra");
    expect(visible).toHaveLength(25);
  });

  it("does not hide approved WhatsApp FAQs when another filter is selected", () => {
    const shown = faqGroups(items, "shown").flatMap((group) => group.items);
    expect(shown.map((item) => item.id)).toEqual(["approved"]);
    expect(faqGroups(items, "all").flatMap((group) => group.items)).toHaveLength(items.length);
    expect(faqGroups(items, "off").flatMap((group) => group.items).map((item) => item.id)).toEqual(["off"]);
  });
});

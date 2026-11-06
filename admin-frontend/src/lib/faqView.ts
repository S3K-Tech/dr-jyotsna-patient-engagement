import { FAQ_CATEGORIES, labelFor, type FaqItem } from "../types";

export type FaqFilter = "all" | "shown" | "needs_answer" | "needs_review" | "off";

export function matchesFaqFilter(item: FaqItem, filter: FaqFilter) {
  if (filter === "shown") return item.shown_to_patients;
  if (filter === "needs_answer") return item.answer_status === "needs_answer";
  if (filter === "needs_review") return item.answer_status === "needs_review";
  if (filter === "off") return !item.active;
  return true;
}

export type FaqGroup = {
  value: string;
  label: string;
  all: FaqItem[];
  items: FaqItem[];
};

/** Same predicate as the filter counts. Categories missing from the preset still appear. */
export function faqGroups(items: FaqItem[], filter: FaqFilter): FaqGroup[] {
  const known = new Set<string>(FAQ_CATEGORIES.map(([value]) => value));
  const ordered = [
    ...FAQ_CATEGORIES.map(([value]) => value),
    ...items.map((item) => item.category).filter((category) => !known.has(category)),
  ];
  const seen = new Set<string>();
  const groups: FaqGroup[] = [];
  for (const value of ordered) {
    if (seen.has(value)) continue;
    seen.add(value);
    const all = items.filter((item) => item.category === value);
    const visible = all.filter((item) => matchesFaqFilter(item, filter));
    if (visible.length === 0) continue;
    groups.push({
      value,
      label: labelFor(FAQ_CATEGORIES, value),
      all,
      items: visible,
    });
  }
  return groups;
}

export function savedFaqAnswer(item: { summary?: string; read_more?: string; answer?: string }) {
  return combinedFaqAnswer(item.summary ?? "", item.read_more ?? "", item.answer ?? "");
}

export function combinedFaqAnswer(summary: string, readMore: string, legacyAnswer = ""): string {
  const summaryText = summary.trim();
  const more = readMore.trim();
  if (summaryText && more) return `${summaryText}\n\n${more}`;
  if (summaryText || more) return summaryText || more;
  return legacyAnswer.trim();
}

const TIME: Intl.DateTimeFormatOptions = { hour: "numeric", minute: "2-digit" };
const WEEKDAY: Intl.DateTimeFormatOptions = { weekday: "long", day: "numeric", month: "short" };

function at(value: string) {
  return new Date(value);
}

function sameDay(left: Date, right: Date) {
  return left.getFullYear() === right.getFullYear() && left.getMonth() === right.getMonth() && left.getDate() === right.getDate();
}

export function messageClock(value: string) {
  return at(value).toLocaleTimeString([], TIME);
}

export function listStamp(value: string | null | undefined) {
  if (!value) return "";
  const when = at(value);
  const now = new Date();
  if (sameDay(when, now)) return when.toLocaleTimeString([], TIME);
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (sameDay(when, yesterday)) return "Yesterday";
  if (now.getTime() - when.getTime() < 6 * 24 * 60 * 60 * 1000) {
    return when.toLocaleDateString([], { weekday: "short" });
  }
  return when.toLocaleDateString([], { day: "numeric", month: "short" });
}

export function dateSeparator(value: string, previous: string | null) {
  const current = at(value);
  if (previous && sameDay(current, at(previous))) return null;
  const now = new Date();
  if (sameDay(current, now)) return "Today";
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (sameDay(current, yesterday)) return "Yesterday";
  return current.toLocaleDateString([], WEEKDAY);
}

export function initials(name: string, phone: string) {
  const source = (name || phone || "?").trim();
  const parts = source.split(/\s+/).filter(Boolean);
  if (parts.length >= 2) return `${parts[0][0]}${parts[1][0]}`.toUpperCase();
  return source.slice(0, 2).toUpperCase();
}

export function displayName(name: string, phone: string) {
  const trimmed = (name || "").trim();
  if (trimmed && trimmed.toLowerCase() !== "whatsapp contact") return trimmed;
  return phone || "Unknown patient";
}

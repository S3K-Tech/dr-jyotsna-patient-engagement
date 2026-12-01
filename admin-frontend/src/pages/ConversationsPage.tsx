import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { LoadingBlock, when } from "../components/Layout";
import { displayName, initials, listStamp } from "../lib/conversationTime";
import { ConversationChat } from "./ConversationDetailPage";
import { api } from "../services/api";
import { ATTENTION_REASONS, type Conversation, type ConversationOverview } from "../types";

type InboxTab = "all" | "unread" | "attention";
type DeskTab = "inbox" | "today";

const INBOX_TABS: Array<{ value: InboxTab; label: string; empty: string }> = [
  { value: "all", label: "All", empty: "No conversations yet." },
  { value: "unread", label: "Unread", empty: "No unread conversations." },
  { value: "attention", label: "Needs attention", empty: "Nothing needs a person right now." },
];

export function ConversationsPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [desk, setDesk] = useState<DeskTab>("inbox");
  const [overview, setOverview] = useState<ConversationOverview | null>(null);
  const [items, setItems] = useState<Conversation[]>([]);
  const [tab, setTab] = useState<InboxTab>("all");
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const handle = window.setTimeout(() => setQuery(search.trim()), 200);
    return () => window.clearTimeout(handle);
  }, [search]);

  function loadOverview() {
    return api<ConversationOverview>("/api/conversations/overview").then(setOverview);
  }

  function loadList() {
    const params = new URLSearchParams({ limit: "200" });
    if (tab !== "all") params.set("kind", tab);
    if (query) params.set("q", query);
    return api<{ items: Conversation[] }>(`/api/conversations?${params}`).then((result) => setItems(result.items));
  }

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    Promise.all([loadOverview(), loadList()])
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [tab, query]);

  function refresh() {
    void loadOverview();
    void loadList();
  }

  const unreadCount = items.filter((item) => item.unread).length;

  return (
    <div className="flex h-full min-h-0 flex-col bg-paper">
      <div className="flex items-center justify-between gap-3 border-b border-line bg-white px-4 py-3">
        <div>
          <h1 className="font-display text-2xl">Conversations</h1>
          <p className="text-xs text-ink/55">WhatsApp inbox for the clinic. Needs attention stays until someone marks it resolved.</p>
        </div>
        <div className="flex gap-2" role="tablist">
          <button type="button" role="tab" aria-selected={desk === "inbox"} className={pill(desk === "inbox")} onClick={() => setDesk("inbox")}>
            Inbox
          </button>
          <button type="button" role="tab" aria-selected={desk === "today"} className={pill(desk === "today")} onClick={() => setDesk("today")}>
            Today
            {overview && <span className="ml-2 rounded-full bg-black/10 px-2 py-0.5 text-xs">{overview.active_today ?? 0}</span>}
          </button>
        </div>
      </div>
      {error && <p className="border-b border-clay/20 bg-white px-4 py-2 text-sm text-clay">{error}</p>}

      {desk === "today" ? (
        <DailyOverview overview={overview} loading={loading} onOpen={(conversationId) => { setDesk("inbox"); navigate(`/conversations/${conversationId}`); }} />
      ) : (
        <div className="grid min-h-0 flex-1 lg:grid-cols-[340px_1fr]">
          <aside className="flex min-h-0 flex-col border-b border-line bg-white lg:border-b-0 lg:border-r">
            <div className="border-b border-line p-3">
              <input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search name or phone"
                aria-label="Search conversations"
              />
              <div className="mt-3 flex flex-wrap gap-1.5" role="tablist">
                {INBOX_TABS.map((item) => (
                  <button
                    key={item.value}
                    type="button"
                    role="tab"
                    aria-selected={tab === item.value}
                    onClick={() => setTab(item.value)}
                    className={pill(tab === item.value)}
                  >
                    {item.label}
                    {item.value === "attention" && overview && (
                      <span className={`ml-1.5 rounded-full px-1.5 py-0.5 text-[10px] ${overview.needs_attention > 0 ? "bg-clay text-white" : "bg-black/10"}`}>
                        {overview.needs_attention}
                      </span>
                    )}
                    {item.value === "unread" && (
                      <span className="ml-1.5 rounded-full bg-black/10 px-1.5 py-0.5 text-[10px]">{tab === "unread" ? items.length : unreadCount}</span>
                    )}
                  </button>
                ))}
              </div>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto">
              {loading && items.length === 0 && <LoadingBlock label="Loading conversations…" />}
              {items.map((conversation) => (
                <ConversationRow
                  key={conversation.id}
                  conversation={conversation}
                  active={conversation.id === id}
                  onSelect={() => navigate(`/conversations/${conversation.id}`)}
                />
              ))}
              {!loading && items.length === 0 && (
                <p className="px-4 py-6 text-sm text-ink/55">{INBOX_TABS.find((item) => item.value === tab)?.empty}</p>
              )}
            </div>
          </aside>
          <section className="h-[28rem] min-h-0 lg:h-full">
            {id ? (
              <ConversationChat conversationId={id} onChanged={refresh} />
            ) : (
              <div className="flex h-full items-center justify-center bg-[#efeae2] px-6 text-center text-sm text-ink/55">
                Select a conversation to read and reply.
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}

function ConversationRow({
  conversation,
  active,
  onSelect,
}: {
  conversation: Conversation;
  active: boolean;
  onSelect: () => void;
}) {
  const name = displayName(conversation.patient_name, conversation.patient_phone);
  const preview = conversation.last_message || conversation.last_patient_message || "No messages yet";
  const reason = conversation.attention_reason ? ATTENTION_REASONS[conversation.attention_reason] ?? "Other" : "";
  return (
    <button
      type="button"
      onClick={onSelect}
      className={`flex w-full gap-3 border-b border-line px-3 py-3 text-left hover:bg-paper ${active ? "bg-[#e7f3f1]" : ""}`}
    >
      <span className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-deep text-xs font-medium text-white">
        {initials(conversation.patient_name, conversation.patient_phone)}
      </span>
      <span className="min-w-0 flex-1">
        <span className="flex items-center justify-between gap-2">
          <span className={`truncate text-sm ${conversation.unread ? "font-semibold" : "font-medium"}`}>{name}</span>
          <span className="shrink-0 text-[11px] text-ink/45">{listStamp(conversation.last_message_at)}</span>
        </span>
        <span className="mt-0.5 flex items-center gap-2">
          <span className={`min-w-0 flex-1 truncate text-xs ${conversation.unread ? "font-medium text-ink" : "text-ink/60"}`}>{preview}</span>
          {conversation.unread && <span className="h-2 w-2 shrink-0 rounded-full bg-tide" aria-label="Unread" />}
        </span>
        <span className="mt-1 flex flex-wrap gap-1">
          {conversation.attention_required && (
            <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-medium text-clay">Needs attention{reason ? ` · ${reason}` : ""}</span>
          )}
        </span>
      </span>
    </button>
  );
}

export function DailyOverview({
  overview,
  loading,
  onOpen,
}: {
  overview: ConversationOverview | null;
  loading: boolean;
  onOpen: (id: string) => void;
}) {
  const cards = overview
    ? [
        ["Active today", overview.active_today ?? 0],
        ["New today", overview.new_today ?? 0],
        ["Incoming messages", overview.incoming_today ?? 0],
        ["Awaiting staff reply", overview.awaiting_staff_reply ?? 0],
        ["Needs attention", overview.needs_attention],
        ["Resolved today", overview.resolved_today ?? 0],
      ]
    : [];
  return (
    <div className="min-h-0 flex-1 overflow-y-auto p-4">
      {loading && !overview && <LoadingBlock label="Loading today’s overview…" />}
      {overview && (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {cards.map(([label, value]) => (
              <article key={label} className="panel p-4">
                <p className="text-sm text-ink/60">{label}</p>
                <p className="mt-1 font-display text-3xl">{value}</p>
              </article>
            ))}
          </div>
          <section className="panel mt-4 overflow-hidden">
            <h2 className="border-b border-line px-5 py-3 font-display text-xl">Today’s conversations</h2>
            <div className="divide-y divide-line">
              {(overview.today_items ?? []).map((item) => (
                <button key={item.id} type="button" onClick={() => onOpen(item.id)} className="flex w-full items-start justify-between gap-3 px-5 py-3 text-left hover:bg-paper">
                  <span>
                    <span className="font-medium">{displayName(item.patient_name, item.patient_phone)}</span>
                    {item.attention_required && <span className="ml-2 text-xs text-clay">Needs attention</span>}
                    <span className="mt-1 block text-sm text-ink/70">{item.last_message || "No message text"}</span>
                  </span>
                  <span className="shrink-0 text-xs text-ink/45">{listStamp(item.last_message_at)}</span>
                </button>
              ))}
              {(overview.today_items ?? []).length === 0 && <p className="px-5 py-6 text-sm text-ink/55">No conversation activity today.</p>}
            </div>
          </section>
        </>
      )}
    </div>
  );
}

export function NeedsAttentionRows({ items }: { items: ConversationOverview["attention_items"] }) {
  return (
    <>
      {items.map((item) => (
        <article key={item.id} className="flex flex-wrap items-start justify-between gap-4 border-l-4 border-clay bg-amber-50 px-5 py-4">
          <div>
            <p className="font-medium">
              <span className="mr-2 inline-block h-2.5 w-2.5 rounded-full bg-clay" aria-label="Needs attention" />
              {item.patient_name}
            </p>
            <p className="text-sm text-ink/60">{item.patient_phone}</p>
            <p className="mt-2 text-sm">“{item.last_message || "No message text"}”</p>
            <p className="mt-1 text-sm text-clay">{item.reason_label}</p>
            <p className="mt-1 text-xs text-ink/50">
              Latest message {when(item.last_message_at)}
              {item.attention_at ? ` · Flagged ${when(item.attention_at)}` : ""}
            </p>
          </div>
          <Link className="secondary" to={`/conversations/${item.id}`}>
            Open conversation
          </Link>
        </article>
      ))}
    </>
  );
}

function pill(active: boolean) {
  return `rounded-full border px-3 py-1.5 text-sm ${active ? "border-deep bg-deep text-white" : "border-line bg-white text-ink/80 hover:bg-paper"}`;
}

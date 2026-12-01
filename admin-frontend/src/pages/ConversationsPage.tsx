import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { LoadingBlock, PageHeader, StatusBadge, when } from "../components/Layout";
import { api } from "../services/api";
import { ATTENTION_REASONS, type AttentionItem, type Conversation, type ConversationOverview } from "../types";

type Tab = "attention" | "human" | "faq" | "resolved";

const TABS: Array<{ value: Tab; label: string; count: (overview: ConversationOverview) => number; empty: string }> = [
  { value: "attention", label: "Needs attention", count: (o) => o.needs_attention, empty: "Nothing needs a person right now." },
  { value: "human", label: "Human conversations", count: (o) => o.human_conversations, empty: "No conversations are with the clinic team." },
  { value: "faq", label: "FAQ conversations", count: (o) => o.faq_conversations, empty: "No FAQ conversations yet." },
  { value: "resolved", label: "Resolved", count: (o) => o.resolved, empty: "No resolved conversations yet." },
];

export function ConversationsPage() {
  const [overview, setOverview] = useState<ConversationOverview | null>(null);
  const [tab, setTab] = useState<Tab>("attention");
  const [lists, setLists] = useState<Partial<Record<Tab, Conversation[]>>>({});
  const [loadingTab, setLoadingTab] = useState<Tab | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    api<ConversationOverview>("/api/conversations/overview")
      .then((result) => {
        if (!cancelled) setOverview(result);
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (tab === "attention" || lists[tab]) return;
    let cancelled = false;
    setLoadingTab(tab);
    api<{ items: Conversation[] }>(`/api/conversations?kind=${tab}`)
      .then((result) => {
        if (!cancelled) setLists((current) => ({ ...current, [tab]: result.items }));
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      })
      .finally(() => {
        if (!cancelled) setLoadingTab((current) => (current === tab ? null : current));
      });
    return () => {
      cancelled = true;
    };
  }, [tab, lists]);

  const active = TABS.find((item) => item.value === tab)!;

  return (
    <div>
      <PageHeader title="Conversations" />
      <p className="mb-6 max-w-2xl text-sm text-ink/70">
        Saved FAQ answers are sent automatically and stay under FAQ conversations. Needs attention lists only the patients who are waiting for someone from the clinic.
      </p>
      {error && <p className="mb-4 text-clay">{error}</p>}

      <div className="mb-4 flex flex-wrap gap-2" role="tablist">
        {TABS.map((item) => (
          <button
            key={item.value}
            type="button"
            role="tab"
            aria-selected={tab === item.value}
            onClick={() => setTab(item.value)}
            className={`rounded-full border px-4 py-2 text-sm transition-colors ${
              tab === item.value ? "border-deep bg-deep text-white" : "border-line bg-white text-ink/80 hover:bg-paper"
            }`}
          >
            {item.label}
            {overview && (
              <span className={`ml-2 rounded-full px-2 py-0.5 text-xs ${
                item.value === "attention" && item.count(overview) > 0 ? "bg-clay text-white" : "bg-black/10"
              }`}>
                {item.count(overview)}
              </span>
            )}
          </button>
        ))}
      </div>

      <section className="panel overflow-hidden">
        <h2 className="border-b border-line px-5 py-4 font-display text-2xl">{active.label}</h2>
        <div className="divide-y divide-line">
          {tab === "attention" ? (
            <>
              {!overview && !error && <LoadingBlock label="Loading conversations…" />}
              <NeedsAttentionRows items={overview?.attention_items ?? []} />
              {overview && overview.attention_items.length === 0 && <Empty text={active.empty} />}
            </>
          ) : (
            <>
              {(lists[tab] ?? []).map((conversation) => (
                <Row
                  key={conversation.id}
                  id={conversation.id}
                  name={conversation.patient_name}
                  phone={conversation.patient_phone}
                  status={conversation.status}
                  message={conversation.last_patient_message}
                  reason={conversation.attention_reason ? ATTENTION_REASONS[conversation.attention_reason] ?? "Other" : ""}
                  at={conversation.last_message_at}
                  chatbotOn={conversation.ai_enabled && conversation.status !== "pending_human"}
                  unanswered={conversation.attention_reason === "faq_not_found"}
                />
              ))}
              {lists[tab]?.length === 0 && <Empty text={active.empty} />}
              {!lists[tab] && <LoadingBlock label={loadingTab === tab ? "Loading conversations…" : "Loading…"} />}
            </>
          )}
        </div>
      </section>
    </div>
  );
}

export function NeedsAttentionRows({ items }: { items: AttentionItem[] }) {
  return (
    <>
      {items.map((item) => (
        <Row
          key={item.id}
          id={item.id}
          name={item.patient_name}
          phone={item.patient_phone}
          status={item.status}
          message={item.last_message}
          reason={item.reason_label}
          at={item.last_message_at}
          escalatedAt={item.attention_at}
          highlighted
          chatbotOn={item.ai_enabled !== false && item.status !== "pending_human"}
          unanswered={item.reason === "faq_not_found"}
        />
      ))}
    </>
  );
}

function Row({
  id,
  name,
  phone,
  status,
  message,
  reason,
  at,
  escalatedAt,
  highlighted = false,
  chatbotOn,
  unanswered,
}: {
  id: string;
  name: string;
  phone: string;
  status: string;
  message: string;
  reason: string;
  at: string | null;
  escalatedAt?: string | null;
  highlighted?: boolean;
  chatbotOn: boolean;
  unanswered: boolean;
}) {
  return (
    <article
      className={`flex flex-wrap items-start justify-between gap-4 px-5 py-4 ${
        highlighted ? "border-l-4 border-clay bg-amber-50" : ""
      }`}
    >
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          {highlighted && (
            <span className="inline-block h-2.5 w-2.5 rounded-full bg-clay" aria-label="Needs attention" />
          )}
          <p className="font-medium">{name}</p>
          <span className="text-sm text-ink/60">{phone}</span>
          <StatusBadge value={status} />
          <span className="text-xs text-ink/60">{chatbotOn ? "Chatbot on" : "Chatbot paused"}</span>
          {unanswered && <span className="text-xs text-clay">Unanswered question</span>}
        </div>
        <p className="mt-2 text-sm text-ink/80">“{message || "No message text"}”</p>
        {reason && <p className="mt-1 text-sm text-clay">{reason}</p>}
        <p className="mt-1 text-xs text-ink/50">
          Latest message {when(at)}
          {escalatedAt ? ` · Flagged ${when(escalatedAt)}` : ""}
        </p>
      </div>
      <Link className="secondary" to={`/conversations/${id}`}>
        Open conversation
      </Link>
    </article>
  );
}

function Empty({ text }: { text: string }) {
  return <p className="px-5 py-6 text-sm text-ink/60">{text}</p>;
}

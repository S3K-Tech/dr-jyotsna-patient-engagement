import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { PageHeader, StatusBadge, when } from "../components/Layout";
import { api } from "../services/api";
import type { Conversation, ConversationOverview } from "../types";

export function ConversationsPage() {
  const [overview, setOverview] = useState<ConversationOverview | null>(null);
  const [faqItems, setFaqItems] = useState<Conversation[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<ConversationOverview>("/api/conversations/overview")
      .then(setOverview)
      .catch((err: Error) => setError(err.message));
  }, []);

  function showFaqConversations() {
    setError("");
    api<{ items: Conversation[] }>("/api/conversations?kind=faq")
      .then((result) => setFaqItems(result.items))
      .catch((err: Error) => setError(err.message));
  }

  const cards = overview
    ? [
        ["FAQ conversations", overview.faq_conversations],
        ["Resolved automatically", overview.resolved_automatically],
        ["Needs attention", overview.needs_attention],
        ["Human conversations", overview.human_conversations],
      ]
    : [];

  return (
    <div>
      <PageHeader title="Conversations" />
      <p className="mb-6 max-w-2xl text-sm text-ink/70">
        Saved answers are sent automatically. This page is for conversations that need someone from the clinic.
      </p>
      {error && <p className="mb-4 text-clay">{error}</p>}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map(([label, value]) => (
          <article key={String(label)} className="panel p-5">
            <p className="text-sm text-ink/60">{label}</p>
            <p className="mt-2 font-display text-4xl">{value}</p>
          </article>
        ))}
      </div>

      <section className="panel mt-6 overflow-hidden">
        <h2 className="border-b border-line px-5 py-4 font-display text-2xl">Needs your attention</h2>
        <div className="divide-y divide-line">
          {(overview?.attention_items ?? []).map((item) => (
            <article key={item.id} className="flex flex-wrap items-start justify-between gap-4 px-5 py-4">
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <p className="font-medium">{item.patient_name}</p>
                  <span className="text-sm text-ink/60">{item.patient_phone}</span>
                  <StatusBadge value={item.status} />
                </div>
                <p className="mt-2 text-sm text-ink/80">“{item.last_message || "No message text"}”</p>
                <p className="mt-1 text-sm text-clay">{item.reason_label}</p>
                <p className="mt-1 text-xs text-ink/50">{when(item.last_message_at)}</p>
              </div>
              <Link className="secondary" to={`/conversations/${item.id}`}>
                Open conversation
              </Link>
            </article>
          ))}
          {overview && overview.attention_items.length === 0 && (
            <p className="px-5 py-6 text-sm text-ink/60">Nothing needs a person right now.</p>
          )}
        </div>
      </section>

      <div className="mt-6">
        {faqItems === null ? (
          <button className="secondary" type="button" onClick={showFaqConversations}>
            View all FAQ conversations
          </button>
        ) : (
          <section className="panel overflow-hidden">
            <h2 className="border-b border-line px-5 py-4 font-display text-2xl">FAQ conversations</h2>
            <div className="divide-y divide-line">
              {faqItems.map((conversation) => (
                <Link key={conversation.id} className="block px-5 py-4 hover:bg-paper" to={`/conversations/${conversation.id}`}>
                  <div className="flex items-center justify-between gap-3">
                    <div>
                      <p className="font-medium">{conversation.patient_name}</p>
                      <p className="text-sm text-ink/60">{conversation.patient_phone}</p>
                    </div>
                    <StatusBadge value={conversation.status} />
                  </div>
                  <p className="mt-2 text-xs text-ink/50">{when(conversation.last_message_at)}</p>
                </Link>
              ))}
              {faqItems.length === 0 && <p className="px-5 py-6 text-sm text-ink/60">No FAQ conversations yet.</p>}
            </div>
          </section>
        )}
      </div>
    </div>
  );
}

import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { PageHeader, StatusBadge, when } from "../components/Layout";
import { api } from "../services/api";
import type { Conversation } from "../types";

export function ConversationsPage() {
  const [items, setItems] = useState<Conversation[]>([]);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const params = status ? `?status=${status}` : "";
    api<{ items: Conversation[] }>(`/api/conversations${params}`)
      .then((result) => setItems(result.items))
      .catch((err: Error) => setError(err.message));
  }, [status]);

  return (
    <div>
      <PageHeader title="Conversations" />
      {error && <p className="mb-4 text-clay">{error}</p>}
      <select className="mb-4 max-w-xs" value={status} onChange={(event) => setStatus(event.target.value)}>
        <option value="">All</option>
        <option value="open">Open</option>
        <option value="pending_human">Needs a person</option>
        <option value="resolved">Resolved</option>
      </select>
      <div className="space-y-3">
        {items.map((conversation) => (
          <Link key={conversation.id} className="panel block p-4" to={`/conversations/${conversation.id}`}>
            <div className="flex items-center justify-between gap-3">
              <div>
                <p className="font-medium">{conversation.patient_name}</p>
                <p className="text-sm text-ink/60">{conversation.patient_phone}</p>
              </div>
              <StatusBadge value={conversation.status} />
            </div>
            <p className="mt-2 text-sm text-ink/70">
              {conversation.ai_enabled ? "AI on" : "AI off"} · {when(conversation.last_message_at)}
            </p>
          </Link>
        ))}
        {items.length === 0 && <p className="text-ink/60">No WhatsApp conversations yet.</p>}
      </div>
    </div>
  );
}

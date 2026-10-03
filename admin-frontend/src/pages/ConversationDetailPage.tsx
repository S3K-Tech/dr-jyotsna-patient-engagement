import { FormEvent, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { PageHeader, StatusBadge, when } from "../components/Layout";
import { api } from "../services/api";
import type { Conversation } from "../types";

export function ConversationDetailPage() {
  const { id } = useParams();
  const [conversation, setConversation] = useState<Conversation | null>(null);
  const [body, setBody] = useState("");
  const [error, setError] = useState("");

  function load() {
    api<Conversation>(`/api/conversations/${id}`).then(setConversation).catch((err: Error) => setError(err.message));
  }

  useEffect(() => {
    load();
  }, [id]);

  async function act(path: string, payload?: object) {
    setError("");
    try {
      const next = await api<Conversation>(`/api/conversations/${id}/${path}`, {
        method: "POST",
        body: payload ? JSON.stringify(payload) : undefined,
      });
      setConversation(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed");
    }
  }

  async function reply(event: FormEvent) {
    event.preventDefault();
    await act("reply", { body });
    setBody("");
  }

  if (!conversation) {
    return <p>{error || "Loading conversation…"}</p>;
  }

  return (
    <div>
      <PageHeader title={conversation.patient_name} action={<StatusBadge value={conversation.status} />} />
      <p className="mb-4 text-sm text-ink/70">{conversation.patient_phone} · AI {conversation.ai_enabled ? "enabled" : "disabled"}</p>
      {error && <p className="mb-4 text-clay">{error}</p>}
      <div className="mb-4 flex flex-wrap gap-2">
        <button className="secondary" type="button" onClick={() => act("takeover")}>Take over</button>
        <button className="secondary" type="button" onClick={() => act("ai", { enabled: !conversation.ai_enabled })}>
          {conversation.ai_enabled ? "Disable AI" : "Enable AI"}
        </button>
        <button className="secondary" type="button" onClick={() => act("resolve")}>Mark resolved</button>
      </div>
      <div className="panel space-y-3 p-4">
        {conversation.messages.map((message) => (
          <article key={message.id} className={message.sender === "patient" ? "mr-10" : "ml-10 text-right"}>
            <p className="text-xs text-ink/50">
              {message.sender}{message.ai_generated ? " · AI" : ""} · {when(message.created_at)}
            </p>
            <p className="mt-1 inline-block rounded-2xl bg-white px-3 py-2 text-sm">{message.content}</p>
          </article>
        ))}
        {conversation.messages.length === 0 && <p className="text-sm text-ink/60">No messages stored.</p>}
      </div>
      <form className="mt-4 flex gap-2" onSubmit={reply}>
        <input value={body} onChange={(event) => setBody(event.target.value)} placeholder="Reply in the open 24-hour window" />
        <button className="primary" type="submit">Send</button>
      </form>
    </div>
  );
}

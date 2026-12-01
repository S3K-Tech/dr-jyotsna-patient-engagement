import { FormEvent, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { PageHeader, StatusBadge, when } from "../components/Layout";
import { useAuth } from "../hooks/useAuth";
import { can } from "../lib/access";
import { api, errorDetail } from "../services/api";
import { ATTENTION_REASONS, type Conversation } from "../types";

const SENDER_LABELS: Record<string, string> = {
  patient: "Patient",
  admin: "Clinic team",
  system: "FAQ assistant",
  ai: "FAQ assistant",
};

export function ConversationDetailPage() {
  const { admin } = useAuth();
  const { id } = useParams();
  const [conversation, setConversation] = useState<Conversation | null>(null);
  const [body, setBody] = useState("");
  const [bodyError, setBodyError] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState<null | "takeover" | "release" | "resolve" | "reply">(null);
  const lock = useRef(false);

  function load() {
    api<Conversation>(`/api/conversations/${id}`).then(setConversation).catch((err: Error) => setError(err.message));
  }

  useEffect(() => {
    load();
  }, [id]);

  async function act(path: "takeover" | "release" | "resolve" | "reply", payload?: object) {
    if (lock.current) return false;
    lock.current = true;
    setPending(path);
    setError("");
    try {
      const next = await api<Conversation>(`/api/conversations/${id}/${path}`, {
        method: "POST",
        body: payload ? JSON.stringify(payload) : undefined,
      });
      setConversation(next);
      return true;
    } catch (err) {
      setError(errorDetail(err, "Action failed").message);
      return false;
    } finally {
      lock.current = false;
      setPending(null);
    }
  }

  async function reply(event: FormEvent) {
    event.preventDefault();
    if (!body.trim()) {
      setBodyError("Write a reply before sending.");
      return;
    }
    setBodyError("");
    const sent = await act("reply", { body });
    if (sent) setBody("");
  }

  if (!conversation) {
    return <p>{error || "Loading conversation…"}</p>;
  }

  const reason = conversation.attention_reason
    ? ATTENTION_REASONS[conversation.attention_reason] ?? "Other"
    : "";
  const chatbotOn = conversation.ai_enabled && conversation.status !== "pending_human";
  const latest = conversation.messages[conversation.messages.length - 1];
  const newPatientMessage = latest?.sender === "patient" && (conversation.attention_required || !chatbotOn);
  const canReply =
    can(admin, "conversations.reply") &&
    conversation.replies_allowed !== false &&
    conversation.service_window_open !== false;

  return (
    <div>
      <PageHeader
        title={conversation.patient_name}
        action={<StatusBadge value={conversation.status} />}
      />
      <p className="mb-4 text-sm text-ink/70">
        <Link className="underline" to="/conversations">Conversations</Link>
        {" · "}
        {conversation.patient_phone}
        {reason ? ` · ${reason}` : ""}
        {chatbotOn ? " · Chatbot on" : " · Chatbot paused"}
        {newPatientMessage ? " · New patient message" : ""}
      </p>
      {conversation.faq_matches && conversation.faq_matches.length > 0 && (
        <ul className="mb-4 space-y-1 text-sm text-ink/70">
          {conversation.faq_matches.map((entry) => (
            <li key={`${entry.created_at}-${entry.faq_slug ?? entry.match_kind}`}>
              {entry.answer_sent ? "Approved answer sent" : "No approved answer sent"}
              {entry.faq_question ? ` · ${entry.faq_question}` : ` · ${entry.match_kind.replaceAll("_", " ")}`}
            </li>
          ))}
        </ul>
      )}
      {error && <p className="mb-4 text-clay">{error}</p>}
      {conversation.attention_required && (
        <div className="mb-4 rounded-xl border border-clay/30 bg-amber-50 px-4 py-3">
          <p className="font-medium text-clay">Needs attention</p>
          <p className="mt-1 text-sm text-ink/80">
            {reason || "A person needs to follow up."} Opening or sending a reply does not clear this.
            Use Mark resolved when the clinic has finished.
          </p>
          {conversation.attention_at && (
            <p className="mt-1 text-xs text-ink/50">Flagged {when(conversation.attention_at)}</p>
          )}
        </div>
      )}
      <div className="mb-4 flex flex-wrap gap-2">
        {can(admin, "conversations.takeover") && (
          <button className="secondary" type="button" disabled={pending !== null || !conversation.ai_enabled} aria-busy={pending === "takeover"} onClick={() => act("takeover")}>
            {pending === "takeover" ? "Saving…" : "Take over"}
          </button>
        )}
        {can(admin, "conversations.release") && (
          <button className="secondary" type="button" disabled={pending !== null || chatbotOn} aria-busy={pending === "release"} onClick={() => act("release")}>
            {pending === "release" ? "Saving…" : "Return to chatbot"}
          </button>
        )}
        {can(admin, "conversations.reply") && (
          <button
            className={conversation.attention_required ? "primary" : "secondary"}
            type="button"
            disabled={pending !== null}
            aria-busy={pending === "resolve"}
            onClick={() => act("resolve")}
          >
            {pending === "resolve" ? "Saving…" : "Mark resolved"}
          </button>
        )}
      </div>
      <div className="panel space-y-3 p-4">
        {conversation.messages.map((message) => (
          <article key={message.id} className={message.sender === "patient" ? "mr-10" : "ml-10 text-right"}>
            <p className="text-xs text-ink/50">
              {SENDER_LABELS[message.sender] ?? "Clinic"} · {when(message.created_at)}
            </p>
            <p className="mt-1 inline-block whitespace-pre-wrap rounded-2xl bg-white px-3 py-2 text-left text-sm">{message.content}</p>
          </article>
        ))}
        {conversation.messages.length === 0 && <p className="text-sm text-ink/60">No messages stored.</p>}
      </div>
      {can(admin, "conversations.reply") && <form className="mt-4 space-y-2" onSubmit={reply}>
        {conversation.reply_block && (
          <p className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
            {conversation.reply_block.message}
          </p>
        )}
        {!conversation.reply_block && conversation.service_window_open === false && (
          <p className="rounded-xl border border-stone-200 bg-stone-50 px-3 py-2 text-sm text-stone-700">
            The 24-hour WhatsApp service window is closed. Send an approved template campaign instead of a free-form reply.
          </p>
        )}
        <div className="flex gap-2">
          <input
            value={body}
            aria-invalid={Boolean(bodyError)}
            disabled={!canReply}
            onChange={(event) => {
              setBody(event.target.value);
              setBodyError("");
            }}
            placeholder="Reply in the open 24-hour window"
          />
          <button className="primary" type="submit" disabled={!canReply || pending !== null} aria-busy={pending === "reply"}>
            {pending === "reply" ? "Sending…" : "Send"}
          </button>
        </div>
        {bodyError && <p className="text-xs text-clay">{bodyError}</p>}
      </form>}
    </div>
  );
}

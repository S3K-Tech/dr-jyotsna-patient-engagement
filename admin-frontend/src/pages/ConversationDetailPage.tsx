import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";
import { Link } from "react-router-dom";
import { StatusBadge, when } from "../components/Layout";
import { useAuth } from "../hooks/useAuth";
import { can } from "../lib/access";
import { dateSeparator, displayName, messageClock } from "../lib/conversationTime";
import { api, errorDetail } from "../services/api";
import { ATTENTION_REASONS, appointmentTypeLabel, formatVisitDate, formatVisitTime, type Conversation } from "../types";

export function ConversationChat({
  conversationId,
  onChanged,
}: {
  conversationId: string;
  onChanged?: () => void;
}) {
  const { admin } = useAuth();
  const [conversation, setConversation] = useState<Conversation | null>(null);
  const [body, setBody] = useState("");
  const [bodyError, setBodyError] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState<null | "takeover" | "release" | "resolve" | "reply">(null);
  const lock = useRef(false);
  const scroller = useRef<HTMLDivElement | null>(null);
  const stickToLatest = useRef(true);

  function apply(next: Conversation, announce = false) {
    setConversation(next);
    if (announce) onChanged?.();
  }

  useEffect(() => {
    let cancelled = false;
    setConversation(null);
    setError("");
    setBody("");
    setBodyError("");
    stickToLatest.current = true;
    api<Conversation>(`/api/conversations/${conversationId}`)
      .then((result) => {
        if (!cancelled) apply(result);
      })
      .catch((err: Error) => {
        if (!cancelled) setError(err.message);
      });
    return () => {
      cancelled = true;
    };
  }, [conversationId]);

  useLayoutEffect(() => {
    if (!stickToLatest.current || !scroller.current) return;
    scroller.current.scrollTop = scroller.current.scrollHeight;
  }, [conversation?.id, conversation?.messages.length]);

  async function act(path: "takeover" | "release" | "resolve" | "reply", payload?: object) {
    if (lock.current) return false;
    lock.current = true;
    setPending(path);
    setError("");
    try {
      const next = await api<Conversation>(`/api/conversations/${conversationId}/${path}`, {
        method: "POST",
        body: payload ? JSON.stringify(payload) : undefined,
      });
      apply(next, true);
      return true;
    } catch (err) {
      setError(errorDetail(err, "Action failed").message);
      return false;
    } finally {
      lock.current = false;
      setPending(null);
    }
  }

  async function send() {
    if (!body.trim()) {
      setBodyError("Write a reply before sending.");
      return;
    }
    setBodyError("");
    const sent = await act("reply", { body });
    if (sent) setBody("");
  }

  function onComposerKey(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      if (pending === null) void send();
    }
  }

  function onScroll() {
    const node = scroller.current;
    if (!node) return;
    stickToLatest.current = node.scrollHeight - node.scrollTop - node.clientHeight < 80;
  }

  if (!conversation) {
    return (
      <div className="flex h-full items-center justify-center bg-[#efeae2] text-sm text-ink/60">
        {error || "Loading conversation…"}
      </div>
    );
  }

  const reason = conversation.attention_reason
    ? ATTENTION_REASONS[conversation.attention_reason] ?? "Other"
    : "";
  const chatbotOn = conversation.ai_enabled && conversation.status !== "pending_human";
  const canReply =
    can(admin, "conversations.reply") &&
    conversation.replies_allowed !== false &&
    conversation.service_window_open !== false;
  const simulated = conversation.reply_delivery !== "live";
  const title = displayName(conversation.patient_name, conversation.patient_phone);
  const visit = conversation.next_appointment;

  return (
    <div className="flex h-full min-h-0 flex-col bg-[#efeae2]">
      <header className="sticky top-0 z-10 flex flex-wrap items-center justify-between gap-3 border-b border-line bg-white px-4 py-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="truncate font-medium">{title}</h2>
            <StatusBadge value={conversation.status} />
          </div>
          <p className="mt-0.5 text-xs text-ink/55">{conversation.patient_phone || "No WhatsApp number"}</p>
          <p className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-xs text-ink/60">
            <span>{chatbotOn ? "Chatbot on" : "Chatbot paused"}</span>
            <span>{conversation.status === "pending_human" ? "Human takeover" : "Bot handling routine replies"}</span>
            {visit && (
              <Link className="underline" to={`/appointments/${visit.id}`}>
                {appointmentTypeLabel(visit.appointment_type, visit.custom_type_name)} · {formatVisitDate(visit.start_time)} {formatVisitTime(visit.start_time)}
              </Link>
            )}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {can(admin, "patients.view") && (
            <Link className="secondary !px-3 !py-1.5 text-sm" to={`/patients/${conversation.patient_id}`}>
              Patient
            </Link>
          )}
          {can(admin, "conversations.takeover") && (
            <button className="secondary !px-3 !py-1.5 text-sm" type="button" disabled={pending !== null || !conversation.ai_enabled} aria-busy={pending === "takeover"} onClick={() => act("takeover")}>
              {pending === "takeover" ? "Saving…" : "Take over"}
            </button>
          )}
          {can(admin, "conversations.release") && (
            <button className="secondary !px-3 !py-1.5 text-sm" type="button" disabled={pending !== null || chatbotOn} aria-busy={pending === "release"} onClick={() => act("release")}>
              {pending === "release" ? "Saving…" : "Return to chatbot"}
            </button>
          )}
          {can(admin, "conversations.reply") && (
            <button
              className={conversation.attention_required ? "primary !px-3 !py-1.5 text-sm" : "secondary !px-3 !py-1.5 text-sm"}
              type="button"
              disabled={pending !== null}
              aria-busy={pending === "resolve"}
              onClick={() => act("resolve")}
            >
              {pending === "resolve" ? "Saving…" : "Mark resolved"}
            </button>
          )}
        </div>
      </header>

      {conversation.attention_required && (
        <div className="border-b border-clay/20 bg-amber-50 px-4 py-2 text-sm">
          <p className="font-medium text-clay">Needs attention{reason ? ` · ${reason}` : ""}</p>
          <p className="text-xs text-ink/70">
            Opening or sending a reply does not clear this. Use Mark resolved when the clinic has finished.
            {conversation.attention_at ? ` Flagged ${when(conversation.attention_at)}.` : ""}
          </p>
        </div>
      )}
      {simulated && (
        <p className="border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-950">
          Outbound replies are in dry run. Messages you send are stored here and are not delivered on WhatsApp.
        </p>
      )}
      {error && <p className="border-b border-clay/20 bg-white px-4 py-2 text-sm text-clay">{error}</p>}

      <div ref={scroller} onScroll={onScroll} className="min-h-0 flex-1 overflow-y-auto px-4 py-4">
        <div className="mx-auto flex max-w-3xl flex-col gap-1">
          {conversation.messages.map((message, index) => {
            const previous = index > 0 ? conversation.messages[index - 1].created_at : null;
            const separator = dateSeparator(message.created_at, previous);
            const kind = bubbleKind(message);
            return (
              <div key={message.id}>
                {separator && (
                  <p className="my-3 text-center text-[11px] font-medium uppercase tracking-wide text-ink/45">
                    <span className="rounded-full bg-white/80 px-3 py-1">{separator}</span>
                  </p>
                )}
                {kind === "system" ? (
                  <p className="my-2 text-center text-xs text-ink/55">{message.content}</p>
                ) : (
                  <article className={`flex ${kind === "incoming" ? "justify-start" : "justify-end"}`}>
                    <div
                      className={`max-w-[78%] rounded-2xl px-3 py-2 text-sm shadow-sm ${
                        kind === "incoming"
                          ? "rounded-tl-md bg-white text-ink"
                          : kind === "chatbot"
                            ? "rounded-tr-md bg-[#e7f3f1] text-ink"
                            : "rounded-tr-md bg-[#d7f0c8] text-ink"
                      }`}
                    >
                      {kind !== "incoming" && (
                        <p className="mb-1 text-[11px] font-medium text-ink/50">
                          {kind === "chatbot" ? "Chatbot" : "Clinic"}
                        </p>
                      )}
                      <p className="whitespace-pre-wrap break-words leading-relaxed">{message.content}</p>
                      <p className="mt-1 flex flex-wrap items-center justify-end gap-2 text-[10px] text-ink/45">
                        <span>{messageClock(message.created_at)}</span>
                        {deliveryLabel(message.delivery_status, message.delivery_note, simulated && kind === "staff")}
                      </p>
                    </div>
                  </article>
                )}
              </div>
            );
          })}
          {conversation.messages.length === 0 && <p className="text-center text-sm text-ink/55">No messages stored.</p>}
        </div>
      </div>

      {can(admin, "conversations.reply") && (
        <form
          className="sticky bottom-0 border-t border-line bg-[#f0ece4] px-4 py-3"
          onSubmit={(event) => {
            event.preventDefault();
            void send();
          }}
        >
          {conversation.reply_block && (
            <p className="mb-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
              {conversation.reply_block.message}
            </p>
          )}
          {!conversation.reply_block && conversation.service_window_open === false && (
            <p className="mb-2 rounded-xl border border-stone-200 bg-stone-50 px-3 py-2 text-sm text-stone-700">
              The 24-hour WhatsApp service window is closed. Send an approved template campaign instead of a free-form reply.
            </p>
          )}
          <div className="flex items-end gap-2">
            <textarea
              value={body}
              rows={1}
              aria-invalid={Boolean(bodyError)}
              disabled={!canReply || pending !== null}
              onChange={(event) => {
                setBody(event.target.value);
                setBodyError("");
              }}
              onKeyDown={onComposerKey}
              placeholder={simulated ? "Write a simulated reply" : "Type a message"}
              className="max-h-40 min-h-[44px] flex-1 resize-none rounded-[1.4rem] !py-3"
            />
            <button className="primary shrink-0" type="submit" disabled={!canReply || pending !== null} aria-busy={pending === "reply"}>
              {pending === "reply" ? "Sending…" : simulated ? "Simulate" : "Send"}
            </button>
          </div>
          {bodyError && <p className="mt-1 text-xs text-clay">{bodyError}</p>}
        </form>
      )}
    </div>
  );
}

function bubbleKind(message: { sender: string; content: string; ai_generated: boolean }): "incoming" | "staff" | "chatbot" | "system" {
  if (message.sender === "patient") return "incoming";
  if (message.sender === "admin") return "staff";
  if (message.sender === "ai" || message.ai_generated) return "chatbot";
  if (message.sender === "system") {
    const looksInternal = /was not sent|did not confirm|dry run|simulated/i.test(message.content);
    return looksInternal ? "system" : "chatbot";
  }
  return "staff";
}

function deliveryLabel(status: string | null | undefined, note: string | null | undefined, forceSimulated: boolean) {
  if (status === "sending") return <span>Sending</span>;
  if (status === "failed") return <span className="text-clay">Failed</span>;
  if (status === "skipped" || forceSimulated) {
    return <span className="text-amber-800">{note ? "Not delivered" : "Simulated"}</span>;
  }
  if (status === "sent" || status === "delivered" || status === "read") return <span>Sent</span>;
  return null;
}

export function ConversationDetailPage() {
  return null;
}

import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { PageHeader, StatusBadge, when } from "../components/Layout";
import { api } from "../services/api";
import type { Patient } from "../types";

type History = {
  messages: Array<{
    id: string;
    direction: string;
    content: string;
    status: string;
    created_at: string;
  }>;
};

export function PatientDetailPage() {
  const { id } = useParams();
  const [patient, setPatient] = useState<Patient | null>(null);
  const [history, setHistory] = useState<History | null>(null);
  const [source, setSource] = useState("Front desk");
  const [error, setError] = useState("");

  function load() {
    Promise.all([api<Patient>(`/api/patients/${id}`), api<History>(`/api/patients/${id}/history`)])
      .then(([nextPatient, nextHistory]) => {
        setPatient(nextPatient);
        setHistory(nextHistory);
      })
      .catch((err: Error) => setError(err.message));
  }

  useEffect(() => {
    load();
  }, [id]);

  async function opt(path: string, body?: object) {
    try {
      await api(`/api/patients/${id}/${path}`, { method: "POST", body: body ? JSON.stringify(body) : undefined });
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Update failed");
    }
  }

  if (!patient) {
    return <p>{error || "Loading patient…"}</p>;
  }

  return (
    <div>
      <PageHeader title={patient.name} />
      {error && <p className="mb-4 text-clay">{error}</p>}
      <div className="grid gap-4 lg:grid-cols-2">
        <section className="panel space-y-2 p-5 text-sm">
          <p>Phone {patient.phone_number}</p>
          <p>Email {patient.email || "—"}</p>
          <p>Status <StatusBadge value={patient.status} /></p>
          <p>Preferences {patient.segments.join(", ") || "None"}</p>
          <p>Last interaction {when(patient.last_interaction_at)}</p>
        </section>
        <section className="panel space-y-3 p-5">
          <h2 className="font-display text-2xl">WhatsApp consent</h2>
          {patient.consent ? (
            <div className="text-sm">
              <p>Opted in: {patient.whatsapp_opt_in ? "Yes" : "No"}</p>
              <p>Source: {patient.consent.consent_source || "—"}</p>
              <p>Consent time: {when(patient.consent.consent_timestamp)}</p>
              <p>Opted out: {when(patient.consent.opted_out_at)}</p>
            </div>
          ) : (
            <p className="text-sm">No WhatsApp consent on file.</p>
          )}
          <input value={source} onChange={(event) => setSource(event.target.value)} />
          <div className="flex gap-2">
            <button className="primary" type="button" onClick={() => opt("opt-in", { consent_source: source })}>Record opt-in</button>
            <button className="secondary" type="button" onClick={() => opt("opt-out")}>Record opt-out</button>
          </div>
        </section>
      </div>
      <section className="panel mt-4 p-5">
        <h2 className="font-display text-2xl">Communication history</h2>
        <ul className="mt-3 space-y-3 text-sm">
          {(history?.messages ?? []).map((message) => (
            <li key={message.id} className="border-t border-line pt-3">
              <p className="text-ink/60">{message.direction} · {message.status} · {when(message.created_at)}</p>
              <p>{message.content}</p>
            </li>
          ))}
          {history && history.messages.length === 0 && <li className="text-ink/60">No messages yet.</li>}
        </ul>
      </section>
    </div>
  );
}

import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { PageHeader } from "../components/Layout";
import { ConsultationStatusBadge } from "./ConsultationRequestsPage";
import {
  CONSULTATION_STATUSES,
  consultationServiceLabel,
  consultationSourceLabel,
  consultationStatusLabel,
  statusChangeBody,
  type ConsultationRequest,
} from "../lib/consultationRequest";
import { api, friendlyError } from "../services/api";

export function ConsultationRequestDetailPage() {
  const { id } = useParams();
  const [request, setRequest] = useState<ConsultationRequest | null>(null);
  const [notes, setNotes] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const lock = useRef(false);

  useEffect(() => {
    api<ConsultationRequest>(`/api/consultation-requests/${id}`)
      .then((next) => {
        setRequest(next);
        setNotes(next.notes);
        setError("");
      })
      .catch((err: unknown) => setError(friendlyError(err, "That consultation request could not be loaded.")));
  }, [id]);

  async function changeStatus(status: string) {
    if (lock.current || !request || request.status === status) return;
    lock.current = true;
    setPending(status);
    setError("");
    setNotice("");
    try {
      const updated = await api<ConsultationRequest>(`/api/consultation-requests/${request.id}`, {
        method: "PATCH",
        body: JSON.stringify(statusChangeBody(status)),
      });
      setRequest(updated);
      setNotes(updated.notes);
      setNotice(`Status is now ${consultationStatusLabel(updated.status)}.`);
    } catch (err) {
      setError(friendlyError(err, "The status could not be updated. Please try again."));
    } finally {
      lock.current = false;
      setPending(null);
    }
  }

  async function saveNotes() {
    if (lock.current || !request) return;
    lock.current = true;
    setPending("notes");
    setError("");
    setNotice("");
    try {
      const updated = await api<ConsultationRequest>(`/api/consultation-requests/${request.id}`, {
        method: "PATCH",
        body: JSON.stringify({ notes }),
      });
      setRequest(updated);
      setNotes(updated.notes);
      setNotice("Notes saved.");
    } catch (err) {
      setError(friendlyError(err, "The notes could not be saved. Please try again."));
    } finally {
      lock.current = false;
      setPending(null);
    }
  }

  return (
    <div>
      <PageHeader title="Consultation request" />
      <p className="mb-4 text-sm">
        <Link className="underline" to="/appointments/requests">Back to requests</Link>
        {" · "}
        <Link className="underline" to="/appointments">Appointments</Link>
      </p>
      {error && <p className="mb-4 text-sm text-clay" role="alert">{error}</p>}
      {notice && (
        <p className="mb-4 rounded-xl bg-emerald-50 px-4 py-3 text-sm text-emerald-950" role="status">{notice}</p>
      )}
      {!request && !error && <p className="text-sm text-ink/60">Loading consultation request…</p>}
      {request && (
        <RequestDetailView
          request={request}
          notes={notes}
          pending={pending}
          onNotes={setNotes}
          onSaveNotes={saveNotes}
          onStatus={changeStatus}
        />
      )}
    </div>
  );
}

export function RequestDetailView({
  request,
  notes,
  pending,
  onNotes,
  onSaveNotes,
  onStatus,
}: {
  request: ConsultationRequest;
  notes: string;
  pending: string | null;
  onNotes: (value: string) => void;
  onSaveNotes: () => void;
  onStatus: (status: string) => void;
}) {
  return (
    <div className="panel space-y-4 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-display text-3xl">{request.name}</h2>
          <p className="mt-1 text-sm text-ink/70">{request.phone_number}{request.email ? ` · ${request.email}` : ""}</p>
        </div>
        <ConsultationStatusBadge value={request.status} />
      </div>
      <dl className="grid gap-3 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-ink/60">Concern</dt>
          <dd>{request.concern}</dd>
        </div>
        <div>
          <dt className="text-ink/60">Requested service</dt>
          <dd>{consultationServiceLabel(request.service)}</dd>
        </div>
        <div>
          <dt className="text-ink/60">Preferred timing</dt>
          <dd>{request.preferred_timing || "—"}</dd>
        </div>
        <div>
          <dt className="text-ink/60">Source</dt>
          <dd>{consultationSourceLabel(request.source)}</dd>
        </div>
      </dl>
      <div className="flex flex-wrap gap-3 text-sm">
        {request.patient_id ? (
          <Link className="underline" to={`/patients/${request.patient_id}`}>View patient</Link>
        ) : (
          <span className="text-ink/60">No patient linked</span>
        )}
        {request.appointment_id ? (
          <Link className="underline" to={`/appointments/${request.appointment_id}`}>View appointment</Link>
        ) : request.patient_id ? (
          <Link className="underline" to={`/appointments?request=${request.id}`}>Book appointment</Link>
        ) : (
          <span className="text-ink/60">Link a patient before booking a visit</span>
        )}
      </div>
      <div>
        <p className="mb-2 text-sm text-ink/60">Status</p>
        <div className="flex flex-wrap gap-2">
          {CONSULTATION_STATUSES.map(([value, label]) => (
            <button
              key={value}
              type="button"
              className="secondary"
              aria-pressed={request.status === value}
              disabled={pending !== null}
              onClick={() => onStatus(value)}
            >
              {pending === value ? "Saving…" : label}
            </button>
          ))}
        </div>
      </div>
      <div>
        <label className="mb-1 block text-sm text-ink/70" htmlFor="request-detail-notes">Admin notes</label>
        <textarea
          id="request-detail-notes"
          rows={3}
          value={notes}
          onChange={(event) => onNotes(event.target.value)}
        />
        <button className="secondary mt-2" type="button" disabled={pending !== null} onClick={onSaveNotes}>
          {pending === "notes" ? "Saving…" : "Save notes"}
        </button>
      </div>
    </div>
  );
}

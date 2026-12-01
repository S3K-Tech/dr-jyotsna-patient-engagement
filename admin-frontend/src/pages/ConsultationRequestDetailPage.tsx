import { useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";
import { can } from "../lib/access";
import { AppointmentForm } from "../components/AppointmentForm";
import { when, PageHeader } from "../components/Layout";
import { ConsultationStatusBadge } from "./ConsultationRequestsPage";
import {
  CONSULTATION_SOURCES,
  CONSULTATION_STATUSES,
  canBookRequest,
  canChangeStatus,
  consultationServiceLabel,
  consultationSourceLabel,
  consultationStatusLabel,
  detailDraftFromRequest,
  detailSaveBody,
  statusChangeBody,
  validateDetailDraft,
  type ConsultationDetailDraft,
  type ConsultationRequest,
} from "../lib/consultationRequest";
import { api, errorDetail, friendlyError } from "../services/api";
import { type AppointmentTypeSetting, type Patient } from "../types";

export function ConsultationRequestDetailPage() {
  const { admin } = useAuth();
  const { id } = useParams();
  const [request, setRequest] = useState<ConsultationRequest | null>(null);
  const [detail, setDetail] = useState<ConsultationDetailDraft | null>(null);
  const [notes, setNotes] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [pending, setPending] = useState<string | null>(null);
  const [patientQuery, setPatientQuery] = useState("");
  const [patientResults, setPatientResults] = useState<Patient[]>([]);
  const [sharedPhone, setSharedPhone] = useState("");
  const [bookingOpen, setBookingOpen] = useState(false);
  const [settings, setSettings] = useState<AppointmentTypeSetting[]>([]);
  const lock = useRef(false);

  function applyRequest(next: ConsultationRequest) {
    setRequest(next);
    setDetail(detailDraftFromRequest(next));
    setNotes(next.notes);
  }

  useEffect(() => {
    api<ConsultationRequest>(`/api/consultation-requests/${id}`)
      .then((next) => {
        applyRequest(next);
        setError("");
      })
      .catch((err: unknown) => setError(friendlyError(err, "That consultation request could not be loaded.")));
  }, [id]);

  useEffect(() => {
    if (!request || request.patient_id) return;
    const handle = window.setTimeout(() => {
      const params = new URLSearchParams({ limit: "8" });
      if (patientQuery.trim()) params.set("search", patientQuery.trim());
      api<{ items: Patient[] }>(`/api/patients?${params.toString()}`)
        .then((result) => setPatientResults(result.items))
        .catch(() => setPatientResults([]));
    }, 250);
    return () => window.clearTimeout(handle);
  }, [patientQuery, request]);

  useEffect(() => {
    if (!bookingOpen) return;
    api<AppointmentTypeSetting[]>("/api/appointments/settings")
      .then(setSettings)
      .catch(() => setSettings([]));
  }, [bookingOpen]);

  async function changeStatus(status: string) {
    if (lock.current || !request || request.status === status) return;
    if (!canChangeStatus(request.status, status)) {
      setError("That status change is not allowed.");
      return;
    }
    lock.current = true;
    setPending(status);
    setError("");
    setNotice("");
    try {
      const updated = await api<ConsultationRequest>(`/api/consultation-requests/${request.id}`, {
        method: "PATCH",
        body: JSON.stringify(statusChangeBody(status)),
      });
      applyRequest(updated);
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
      applyRequest(updated);
      setNotice("Notes saved.");
    } catch (err) {
      setError(friendlyError(err, "The notes could not be saved. Please try again."));
    } finally {
      lock.current = false;
      setPending(null);
    }
  }

  async function saveDetails() {
    if (lock.current || !request || !detail) return;
    const problem = validateDetailDraft(detail);
    if (problem) {
      setError(problem);
      return;
    }
    lock.current = true;
    setPending("details");
    setError("");
    setNotice("");
    try {
      const updated = await api<ConsultationRequest>(`/api/consultation-requests/${request.id}`, {
        method: "PATCH",
        body: JSON.stringify(detailSaveBody(detail)),
      });
      applyRequest(updated);
      setNotice("Request details saved.");
    } catch (err) {
      setError(friendlyError(err, "The request could not be saved. Please try again."));
    } finally {
      lock.current = false;
      setPending(null);
    }
  }

  async function linkPatient(patientId: string) {
    if (lock.current || !request) return;
    lock.current = true;
    setPending("link");
    setError("");
    setNotice("");
    try {
      const updated = await api<ConsultationRequest>(`/api/consultation-requests/${request.id}`, {
        method: "PATCH",
        body: JSON.stringify({ patient_id: patientId }),
      });
      applyRequest(updated);
      setPatientQuery("");
      setPatientResults([]);
      setNotice("Patient linked.");
    } catch (err) {
      setError(friendlyError(err, "That patient could not be linked. Please try again."));
    } finally {
      lock.current = false;
      setPending(null);
    }
  }

  async function createPatient(confirmSharedPhone = false) {
    if (lock.current || !request || !detail) return;
    if (
      detail.name.trim() !== request.name ||
      detail.phone_number.trim() !== request.phone_number ||
      detail.concern.trim() !== request.concern ||
      detail.preferred_timing.trim() !== request.preferred_timing
    ) {
      setError("Save the request details before creating a patient.");
      return;
    }
    lock.current = true;
    setPending("patient");
    setError("");
    setNotice("");
    try {
      const updated = await api<ConsultationRequest>(`/api/consultation-requests/${request.id}/patient`, {
        method: "POST",
        body: JSON.stringify({ confirm_shared_phone: confirmSharedPhone }),
      });
      applyRequest(updated);
      setSharedPhone("");
      setNotice("Patient linked. Consent was not changed.");
    } catch (err) {
      const parsed = errorDetail(err, "A patient could not be created from this request.");
      if (parsed.code === "shared_phone") {
        setSharedPhone(parsed.message);
        setError("");
      } else {
        setError(parsed.message);
      }
    } finally {
      lock.current = false;
      setPending(null);
    }
  }

  const timing = settings.find((item) => item.appointment_type === (request?.service || "ent_consultation"));
  const booking = bookingOpen && request?.patient_id && !request.appointment_id ? (
    <AppointmentForm
      mode="create"
      lockedPatient={{ id: request.patient_id, name: request.name, phone_number: request.phone_number }}
      consultationRequestId={request.id}
      initialNotes={[request.concern, request.preferred_timing ? `Preferred timing: ${request.preferred_timing}` : ""]
        .filter(Boolean)
        .join("\n\n")}
      initialType={request.service || "ent_consultation"}
      typeSettings={settings}
      durationMinutes={timing?.duration_minutes ?? 30}
      bufferMinutes={timing?.buffer_before_minutes ?? 60}
      onClose={() => setBookingOpen(false)}
      onSaved={async () => {
        setBookingOpen(false);
        try {
          const updated = await api<ConsultationRequest>(`/api/consultation-requests/${request.id}`);
          applyRequest(updated);
          setNotice("Appointment booked. The request is now scheduled.");
        } catch (err) {
          setError(friendlyError(err, "The appointment was booked, but the request could not be refreshed."));
        }
      }}
    />
  ) : null;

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
      {request && detail && (
        <RequestDetailView
          request={request}
          detail={detail}
          notes={notes}
          pending={pending}
          patientQuery={patientQuery}
          patientResults={patientResults}
          sharedPhone={sharedPhone}
          onDetail={(next) => {
            setDetail(next);
            setError("");
          }}
          onNotes={setNotes}
          onSaveNotes={saveNotes}
          onSaveDetails={saveDetails}
          onStatus={changeStatus}
          onPatientQuery={setPatientQuery}
          onLinkPatient={linkPatient}
          onCreatePatient={() => createPatient(false)}
          onConfirmSharedPhone={() => createPatient(true)}
          onBookingOpen={() => setBookingOpen(true)}
          booking={booking}
          manage={can(admin, "consultations.manage")}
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
  detail,
  onDetail,
  onSaveDetails,
  patientQuery = "",
  patientResults = [],
  onPatientQuery,
  onLinkPatient,
  onCreatePatient,
  sharedPhone = "",
  onConfirmSharedPhone,
  onBookingOpen,
  booking = null,
  manage = true,
}: {
  request: ConsultationRequest;
  notes: string;
  pending: string | null;
  onNotes: (value: string) => void;
  onSaveNotes: () => void;
  onStatus: (status: string) => void;
  detail?: ConsultationDetailDraft;
  onDetail?: (draft: ConsultationDetailDraft) => void;
  onSaveDetails?: () => void;
  patientQuery?: string;
  patientResults?: Patient[];
  onPatientQuery?: (value: string) => void;
  onLinkPatient?: (patientId: string) => void;
  onCreatePatient?: () => void;
  sharedPhone?: string;
  onConfirmSharedPhone?: () => void;
  onBookingOpen?: () => void;
  booking?: ReactNode;
  manage?: boolean;
}) {
  const draft = detail ?? detailDraftFromRequest(request);
  const bookable = canBookRequest(request);

  function updateDetail<K extends keyof ConsultationDetailDraft>(key: K, value: ConsultationDetailDraft[K]) {
    onDetail?.({ ...draft, [key]: value });
  }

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
          <dt className="text-ink/60">Created</dt>
          <dd>{when(request.created_at)}</dd>
        </div>
        <div>
          <dt className="text-ink/60">Last updated</dt>
          <dd>{when(request.updated_at)}</dd>
        </div>
        <div>
          <dt className="text-ink/60">Requested service</dt>
          <dd>{consultationServiceLabel(request.service)}</dd>
        </div>
        <div>
          <dt className="text-ink/60">Source</dt>
          <dd>{consultationSourceLabel(request.source)}</dd>
        </div>
      </dl>
      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <label className="mb-1 block text-sm text-ink/70" htmlFor="request-detail-name">Patient name</label>
          <input
            id="request-detail-name"
            value={draft.name}
            disabled={pending !== null || !manage}
            onChange={(event) => updateDetail("name", event.target.value)}
          />
        </div>
        <div>
          <label className="mb-1 block text-sm text-ink/70" htmlFor="request-detail-phone">Phone number</label>
          <input
            id="request-detail-phone"
            value={draft.phone_number}
            disabled={pending !== null || !manage}
            onChange={(event) => updateDetail("phone_number", event.target.value)}
          />
        </div>
      </div>
      <div>
        <label className="mb-1 block text-sm text-ink/70" htmlFor="request-detail-concern">Concern</label>
        <textarea
          id="request-detail-concern"
          rows={3}
          value={draft.concern}
          disabled={pending !== null || !manage}
          onChange={(event) => updateDetail("concern", event.target.value)}
        />
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <label className="mb-1 block text-sm text-ink/70" htmlFor="request-detail-timing">Preferred timing</label>
          <input
            id="request-detail-timing"
            value={draft.preferred_timing}
            disabled={pending !== null || !manage}
            onChange={(event) => updateDetail("preferred_timing", event.target.value)}
          />
        </div>
        <div>
          <label className="mb-1 block text-sm text-ink/70" htmlFor="request-detail-source">Request source</label>
          <select
            id="request-detail-source"
            value={draft.source}
            disabled={pending !== null || !manage}
            onChange={(event) => updateDetail("source", event.target.value as ConsultationDetailDraft["source"])}
          >
            {CONSULTATION_SOURCES.map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
        </div>
      </div>
      {manage && (
        <button className="secondary" type="button" disabled={pending !== null} onClick={onSaveDetails}>
          {pending === "details" ? "Saving…" : "Save details"}
        </button>
      )}
      <div className="flex flex-wrap gap-3 text-sm">
        {request.patient_id ? (
          <Link className="underline" to={`/patients/${request.patient_id}`}>View patient</Link>
        ) : (
          <span className="text-ink/60">No patient linked</span>
        )}
        {request.appointment_id ? (
          <Link className="underline" to={`/appointments/${request.appointment_id}`}>View appointment</Link>
        ) : bookable ? (
          <>
            <Link className="underline" to={`/appointments?request=${request.id}`}>Book appointment</Link>
            {manage && (
              <button className="secondary" type="button" disabled={pending !== null} onClick={onBookingOpen}>
                Book on this page
              </button>
            )}
          </>
        ) : request.patient_id ? (
          <span className="text-ink/60">This request is closed</span>
        ) : (
          <span className="text-ink/60">Link a patient before booking a visit</span>
        )}
        {request.conversation_id && (
          <Link className="underline" to={`/conversations/${request.conversation_id}`}>View conversation</Link>
        )}
      </div>
      {manage && !request.patient_id && (
        <div>
          <label className="mb-1 block text-sm text-ink/70" htmlFor="request-detail-patient-search">
            Link an existing patient
          </label>
          <input
            id="request-detail-patient-search"
            placeholder="Search patients by name or phone"
            value={patientQuery}
            autoComplete="off"
            onChange={(event) => onPatientQuery?.(event.target.value)}
          />
          {patientResults.length > 0 && (
            <div className="mt-2 max-h-36 overflow-auto rounded-xl border border-line">
              {patientResults.map((patient) => (
                <button
                  key={patient.id}
                  type="button"
                  className="block w-full border-t border-line px-3 py-2 text-left text-sm first:border-t-0 hover:bg-paper"
                  disabled={pending !== null || !manage}
                  onClick={() => onLinkPatient?.(patient.id)}
                >
                  {patient.name} · {patient.phone_number}
                </button>
              ))}
            </div>
          )}
          <button className="secondary mt-2" type="button" disabled={pending !== null} onClick={onCreatePatient}>
            {pending === "patient" ? "Saving…" : "Create patient from this request"}
          </button>
          {sharedPhone && (
            <p className="mt-2 text-sm" role="status">
              {sharedPhone}{" "}
              <button className="underline" type="button" disabled={pending !== null} onClick={onConfirmSharedPhone}>
                Create as a household member
              </button>
            </p>
          )}
        </div>
      )}
      {booking}
      {manage && <div>
        <p className="mb-2 text-sm text-ink/60">Status</p>
        <div className="flex flex-wrap gap-2">
          {CONSULTATION_STATUSES.map(([value, label]) => (
            <button
              key={value}
              type="button"
              className="secondary"
              aria-pressed={request.status === value}
              disabled={pending !== null || !canChangeStatus(request.status, value)}
              onClick={() => onStatus(value)}
            >
              {pending === value ? "Saving…" : label}
            </button>
          ))}
        </div>
      </div>}
      <div>
        <label className="mb-1 block text-sm text-ink/70" htmlFor="request-detail-notes">Staff notes</label>
        <textarea
          id="request-detail-notes"
          rows={3}
          value={notes}
          onChange={(event) => onNotes(event.target.value)}
        />
        {manage && (
          <button className="secondary mt-2" type="button" disabled={pending !== null} onClick={onSaveNotes}>
            {pending === "notes" ? "Saving…" : "Save notes"}
          </button>
        )}
      </div>
    </div>
  );
}

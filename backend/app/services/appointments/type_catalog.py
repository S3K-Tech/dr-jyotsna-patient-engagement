"""Appointment type names shared by booking, reminders, and WhatsApp notices.

The stored value stays the stable key. A custom name is only kept for Other.
"""

from app.models.enums import AppointmentType

TYPE_LABELS = {
    AppointmentType.ent_consultation.value: "ENT consultation",
    AppointmentType.rhinoplasty_consultation.value: "Rhinoplasty consultation",
    AppointmentType.follow_up.value: "Follow-up",
    AppointmentType.audiogram.value: "Audiogram",
    AppointmentType.post_op_visit.value: "Post-op visit",
    AppointmentType.allergy_test.value: "Allergy test",
    AppointmentType.hearing_aid_trial.value: "Hearing aid trial",
    AppointmentType.rhinoplasty_simulation.value: "Rhinoplasty simulation",
    AppointmentType.surgery.value: "Surgery",
    AppointmentType.other.value: "Other",
}

# Every default is a multiple of 15 so a new visit lands on the time grid.
# Follow-up and post-op are the short visits. Surgery is the long one.
DEFAULT_DURATION_MINUTES = {
    AppointmentType.ent_consultation.value: 30,
    AppointmentType.rhinoplasty_consultation.value: 30,
    AppointmentType.follow_up.value: 15,
    AppointmentType.audiogram.value: 30,
    AppointmentType.post_op_visit.value: 15,
    AppointmentType.allergy_test.value: 30,
    AppointmentType.hearing_aid_trial.value: 30,
    AppointmentType.rhinoplasty_simulation.value: 30,
    AppointmentType.surgery.value: 60,
    AppointmentType.other.value: 30,
}

CUSTOM_TYPE_NAME_LIMIT = 80


def display_label(appointment_type: str, custom_type_name: str | None = None) -> str:
    """Name shown on the calendar, in details, and in the WhatsApp type variable."""
    custom = " ".join((custom_type_name or "").split())
    if appointment_type == AppointmentType.other.value and custom:
        return custom
    return TYPE_LABELS.get(appointment_type, appointment_type or "Appointment")


def clean_custom_type_name(appointment_type: str, value: str | None, *, required: bool) -> str:
    """Return the name to store. Non-Other visits do not keep a custom name."""
    cleaned = " ".join((value or "").split())
    if appointment_type != AppointmentType.other.value:
        return ""
    if len(cleaned) > CUSTOM_TYPE_NAME_LIMIT:
        raise ValueError("The appointment name is too long.")
    if required and not cleaned:
        raise ValueError("Enter a name for this appointment.")
    return cleaned

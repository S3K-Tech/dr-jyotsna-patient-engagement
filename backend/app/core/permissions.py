"""Receptionist permissions. The doctor is never limited by this list."""

from app.models.admin_user import AdminUser

# Stored values from before this change. Login keeps working until the migration runs.
LEGACY_DOCTOR_ROLE = "admin"
LEGACY_RECEPTIONIST_ROLE = "staff"
DOCTOR_ROLE = "doctor"
RECEPTIONIST_ROLE = "receptionist"


class PermissionSpec:
    def __init__(self, key: str, group: str, label: str) -> None:
        self.key = key
        self.group = group
        self.label = label


# Staff-management actions are intentionally absent. They stay with the doctor.
CATALOG: tuple[PermissionSpec, ...] = (
    PermissionSpec("dashboard.view", "Dashboard", "View the dashboard"),
    PermissionSpec("patients.view", "Patients", "View patients"),
    PermissionSpec("patients.create", "Patients", "Add patients"),
    PermissionSpec("patients.edit", "Patients", "Edit patients"),
    PermissionSpec("appointments.view", "Appointments", "View appointments"),
    PermissionSpec("appointments.create", "Appointments", "Book appointments"),
    PermissionSpec("appointments.edit", "Appointments", "Reschedule appointments"),
    PermissionSpec("appointments.confirm", "Appointments", "Confirm appointments"),
    PermissionSpec("appointments.cancel", "Appointments", "Cancel appointments"),
    PermissionSpec("consultations.view", "Consultation requests", "View consultation requests"),
    PermissionSpec("consultations.manage", "Consultation requests", "Update consultation requests"),
    PermissionSpec("conversations.view", "WhatsApp conversations", "View conversations"),
    PermissionSpec("conversations.reply", "WhatsApp conversations", "Reply to conversations"),
    PermissionSpec("conversations.takeover", "WhatsApp conversations", "Take over a conversation"),
    PermissionSpec("conversations.release", "WhatsApp conversations", "Hand a conversation back to the chatbot"),
    PermissionSpec("campaigns.view", "Campaigns", "View campaigns"),
    PermissionSpec("campaigns.create", "Campaigns", "Create campaigns"),
    PermissionSpec("campaigns.send", "Campaigns", "Send or schedule campaigns"),
    PermissionSpec("campaigns.cancel", "Campaigns", "Cancel campaigns"),
    PermissionSpec("feedback.view", "Feedback", "View feedback"),
    PermissionSpec("faqs.view", "Chatbot and FAQs", "View frequently asked questions"),
    PermissionSpec("faqs.manage", "Chatbot and FAQs", "Edit frequently asked questions"),
    PermissionSpec("chatbot.configure", "Chatbot and FAQs", "Manage chatbot media"),
    PermissionSpec("analytics.view", "Reports", "View analytics"),
    PermissionSpec("settings.access", "Clinic settings", "Change clinic settings"),
)

PERMISSION_KEYS = {item.key for item in CATALOG}

# Front desk work, made explicit. Patient editing, campaigns, chatbot setup, and reports stay off
# until the doctor turns them on. This also matches what reception staff could already do for
# patients: they could look up and add people, and could not edit a chart.
DEFAULT_RECEPTIONIST_PERMISSIONS: tuple[str, ...] = (
    "dashboard.view",
    "patients.view",
    "patients.create",
    "appointments.view",
    "appointments.create",
    "appointments.edit",
    "appointments.confirm",
    "appointments.cancel",
    "consultations.view",
    "consultations.manage",
    "conversations.view",
    "conversations.reply",
    "feedback.view",
)


def is_doctor(role: str | None) -> bool:
    return role in {DOCTOR_ROLE, LEGACY_DOCTOR_ROLE}


def is_receptionist(role: str | None) -> bool:
    return role in {RECEPTIONIST_ROLE, LEGACY_RECEPTIONIST_ROLE}


def canonical_role(role: str | None) -> str:
    if is_doctor(role):
        return DOCTOR_ROLE
    if is_receptionist(role):
        return RECEPTIONIST_ROLE
    return role or ""


def permission_groups() -> list[dict]:
    groups: list[dict] = []
    for item in CATALOG:
        if not groups or groups[-1]["name"] != item.group:
            groups.append({"name": item.group, "permissions": []})
        groups[-1]["permissions"].append({"key": item.key, "label": item.label})
    return groups


def normalize_permissions(values: list[str]) -> list[str]:
    unknown = [value for value in values if value not in PERMISSION_KEYS]
    if unknown:
        raise ValueError("Unknown permission: " + ", ".join(sorted(set(unknown))))
    selected = set(values)
    return [item.key for item in CATALOG if item.key in selected]


def effective_permissions(user: AdminUser) -> list[str]:
    """What this account may do. The doctor's list is fixed and ignores the stored column."""
    if is_doctor(user.role):
        return [item.key for item in CATALOG]
    if not is_receptionist(user.role):
        return []
    stored = user.permissions
    if stored is None:
        return list(DEFAULT_RECEPTIONIST_PERMISSIONS)
    if not isinstance(stored, list):
        return []
    return [key for key in stored if isinstance(key, str) and key in PERMISSION_KEYS]


def has_permission(user: AdminUser, permission: str) -> bool:
    if is_doctor(user.role):
        return True
    return permission in effective_permissions(user)


def appointment_update_permissions(changes: dict) -> list[str]:
    """Map one appointment edit onto the permissions it needs."""
    needed: list[str] = []
    status = changes.get("status")
    status_value = getattr(status, "value", status)
    if status_value == "confirmed":
        needed.append("appointments.confirm")
    elif status_value == "cancelled":
        needed.append("appointments.cancel")
    elif status_value is not None:
        needed.append("appointments.edit")
    if set(changes) - {"status"}:
        needed.append("appointments.edit")
    if not needed:
        needed.append("appointments.edit")
    return list(dict.fromkeys(needed))


def public_profile(user: AdminUser) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": canonical_role(user.role),
        "is_active": user.is_active,
        "permissions": effective_permissions(user),
    }

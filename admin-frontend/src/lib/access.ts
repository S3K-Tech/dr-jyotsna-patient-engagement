export type AccessUser = {
  role: string;
  permissions?: string[] | null;
} | null;

export type PermissionChoice = { key: string; label: string };
export type PermissionGroup = { name: string; permissions: PermissionChoice[] };

export const PERMISSION_GROUPS: PermissionGroup[] = [
  { name: "Dashboard", permissions: [{ key: "dashboard.view", label: "View the dashboard" }] },
  {
    name: "Patients",
    permissions: [
      { key: "patients.view", label: "View patients" },
      { key: "patients.create", label: "Add patients" },
      { key: "patients.edit", label: "Edit patients" },
    ],
  },
  {
    name: "Appointments",
    permissions: [
      { key: "appointments.view", label: "View appointments" },
      { key: "appointments.create", label: "Book appointments" },
      { key: "appointments.edit", label: "Reschedule appointments" },
      { key: "appointments.confirm", label: "Confirm appointments" },
      { key: "appointments.cancel", label: "Cancel appointments" },
    ],
  },
  {
    name: "Consultation requests",
    permissions: [
      { key: "consultations.view", label: "View consultation requests" },
      { key: "consultations.manage", label: "Update consultation requests" },
    ],
  },
  {
    name: "WhatsApp conversations",
    permissions: [
      { key: "conversations.view", label: "View conversations" },
      { key: "conversations.reply", label: "Reply to conversations" },
      { key: "conversations.takeover", label: "Take over a conversation" },
      { key: "conversations.release", label: "Hand a conversation back to the chatbot" },
    ],
  },
  {
    name: "Campaigns",
    permissions: [
      { key: "campaigns.view", label: "View campaigns" },
      { key: "campaigns.create", label: "Create campaigns" },
      { key: "campaigns.send", label: "Send or schedule campaigns" },
      { key: "campaigns.cancel", label: "Cancel campaigns" },
    ],
  },
  { name: "Feedback", permissions: [{ key: "feedback.view", label: "View feedback" }] },
  {
    name: "Chatbot and FAQs",
    permissions: [
      { key: "faqs.view", label: "View frequently asked questions" },
      { key: "faqs.manage", label: "Edit frequently asked questions" },
      { key: "chatbot.configure", label: "Manage chatbot media" },
    ],
  },
  { name: "Reports", permissions: [{ key: "analytics.view", label: "View analytics" }] },
  {
    name: "Clinic settings",
    permissions: [{ key: "settings.access", label: "Change clinic settings" }],
  },
];

/** Front-desk defaults. The doctor can change every one of these before saving. */
export const DEFAULT_RECEPTIONIST_PERMISSIONS = [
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
];

export type NavChild = { to: string; label: string; permission: string };
export type NavItem = {
  to: string;
  label: string;
  icon: string;
  permission?: string;
  anyOf?: string[];
  doctorOnly?: boolean;
  children?: NavChild[];
};

export const PRIMARY_NAV: NavItem[] = [
  { to: "/patients", label: "Patients", icon: "user", permission: "patients.view" },
  {
    to: "/appointments",
    label: "Appointments",
    icon: "calendar",
    permission: "appointments.view",
    children: [
      { to: "/appointments/requests", label: "Consultation requests", permission: "consultations.view" },
      { to: "/appointments/feedback", label: "Feedback", permission: "feedback.view" },
    ],
  },
  { to: "/campaigns", label: "Campaigns", icon: "megaphone", permission: "campaigns.view" },
  { to: "/conversations", label: "Conversations", icon: "message", permission: "conversations.view" },
  { to: "/analytics", label: "Analytics", icon: "chart", permission: "analytics.view" },
  { to: "/staff", label: "Staff", icon: "user", doctorOnly: true },
];

export const SETTINGS_NAV: NavItem[] = [
  { to: "/faqs", label: "FAQ management", icon: "help", permission: "faqs.view" },
  { to: "/content", label: "Media library", icon: "image", anyOf: ["chatbot.configure", "campaigns.create"] },
  { to: "/templates", label: "WhatsApp templates", icon: "file", permission: "settings.access" },
];

const HOME: Array<{ to: string; permission?: string; doctorOnly?: boolean }> = [
  { to: "/", permission: "dashboard.view" },
  ...PRIMARY_NAV.map((item) => ({ to: item.to, permission: item.permission, doctorOnly: item.doctorOnly })),
  ...PRIMARY_NAV.flatMap((item) => item.children ?? []),
  ...SETTINGS_NAV.map((item) => ({ to: item.to, permission: item.permission, doctorOnly: item.doctorOnly })),
];

export function isDoctor(user: AccessUser): boolean {
  return user?.role === "doctor" || user?.role === "admin";
}

export function isReceptionist(user: AccessUser): boolean {
  return user?.role === "receptionist" || user?.role === "staff";
}

export function roleLabel(role: string | undefined): string {
  if (role === "doctor" || role === "admin") return "Doctor";
  if (role === "receptionist" || role === "staff") return "Receptionist";
  return role ?? "";
}

export function can(user: AccessUser, permission: string): boolean {
  if (!user) return false;
  if (isDoctor(user)) return true;
  if (!isReceptionist(user)) return false;
  const granted = user.permissions;
  const list = granted == null ? DEFAULT_RECEPTIONIST_PERMISSIONS : granted;
  return list.includes(permission);
}

export function allowed(user: AccessUser, item: { permission?: string; anyOf?: string[]; doctorOnly?: boolean }): boolean {
  if (item.doctorOnly) return isDoctor(user);
  if (item.anyOf?.length) return item.anyOf.some((permission) => can(user, permission));
  if (!item.permission) return true;
  return can(user, item.permission);
}

export function visibleNav(user: AccessUser, items: NavItem[]): NavItem[] {
  const visible: NavItem[] = [];
  for (const item of items) {
    const children = (item.children ?? []).filter((child) => can(user, child.permission));
    if (allowed(user, item)) {
      visible.push({ ...item, children });
    } else {
      for (const child of children) {
        visible.push({ to: child.to, label: child.label, icon: item.icon, permission: child.permission });
      }
    }
  }
  return visible;
}

export function firstAllowedPath(user: AccessUser): string | null {
  for (const item of HOME) {
    if (allowed(user, item)) return item.to;
  }
  return null;
}

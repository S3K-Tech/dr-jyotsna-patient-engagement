import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AccessDenied } from "../components/AccessDenied";
import { Layout } from "../components/Layout";
import { can, firstAllowedPath, isDoctor, PRIMARY_NAV, SETTINGS_NAV, visibleNav } from "./access";

const auth = vi.hoisted(() => ({
  admin: { id: "1", email: "doctor@clinic.test", full_name: "Dr Jyotsna", role: "doctor", permissions: [] as string[] },
}));

vi.mock("../services/api", () => ({
  api: vi.fn(() => Promise.resolve({ needs_attention: 3, attention_items: [] })),
}));

vi.mock("../hooks/useAuth", () => ({
  useAuth: () => ({
    admin: auth.admin,
    token: "token",
    login: async () => {},
    logout: () => {},
  }),
}));

const memory = new Map<string, string>();
vi.stubGlobal("sessionStorage", {
  getItem: (key: string) => memory.get(key) ?? null,
  setItem: (key: string, value: string) => memory.set(key, value),
  removeItem: (key: string) => memory.delete(key),
  clear: () => memory.clear(),
});

describe("access decisions", () => {
  it("gives the doctor every permission even when the stored list is empty", () => {
    const doctor = { role: "doctor", permissions: [] as string[] };
    expect(isDoctor(doctor)).toBe(true);
    expect(can(doctor, "patients.edit")).toBe(true);
    expect(can(doctor, "campaigns.send")).toBe(true);
    expect(can({ role: "admin", permissions: [] }, "staff.manage")).toBe(true);
  });

  it("limits a receptionist to the permissions they were given", () => {
    const desk = { role: "receptionist", permissions: ["patients.view"] };
    expect(can(desk, "patients.view")).toBe(true);
    expect(can(desk, "patients.edit")).toBe(false);
    expect(can(desk, "campaigns.view")).toBe(false);
    expect(isDoctor(desk)).toBe(false);
  });

  it("shows every section to the doctor and only permitted sections to a receptionist", () => {
    const doctor = { role: "doctor", permissions: [] as string[] };
    expect(visibleNav(doctor, PRIMARY_NAV).map((item) => item.label)).toEqual([
      "Patients",
      "Appointments",
      "Campaigns",
      "Conversations",
      "Analytics",
      "Staff",
    ]);
    expect(visibleNav(doctor, SETTINGS_NAV).map((item) => item.label)).not.toContain("Staff");

    const desk = { role: "receptionist", permissions: ["patients.view", "feedback.view"] };
    const labels = visibleNav(desk, PRIMARY_NAV).map((item) => item.label);
    expect(labels).toContain("Patients");
    expect(labels).toContain("Feedback");
    expect(labels).not.toContain("Campaigns");
    expect(labels).not.toContain("Analytics");
    expect(visibleNav(desk, SETTINGS_NAV)).toEqual([]);
    expect(firstAllowedPath(desk)).toBe("/patients");
  });
});

describe("navigation and denied access", () => {
  it("renders the full doctor menu, including staff", () => {
    auth.admin = { id: "1", email: "doctor@clinic.test", full_name: "Dr Jyotsna", role: "doctor", permissions: [] };
    const html = renderToStaticMarkup(
      <MemoryRouter>
        <Layout />
      </MemoryRouter>,
    );
    for (const label of ["Dashboard", "Patients", "Appointments", "Campaigns", "Conversations", "Analytics", "Staff"]) {
      expect(html).toContain(label);
    }
    expect(html).toContain("Doctor");
  });

  it("hides modules a receptionist cannot open", () => {
    auth.admin = {
      id: "2",
      email: "desk@clinic.test",
      full_name: "Front Desk",
      role: "receptionist",
      permissions: ["patients.view"],
    };
    const html = renderToStaticMarkup(
      <MemoryRouter>
        <Layout />
      </MemoryRouter>,
    );
    expect(html).toContain("Patients");
    expect(html).not.toContain("Campaigns");
    expect(html).not.toContain("Analytics");
    expect(html).not.toContain(">Staff<");
    expect(html).toContain("Receptionist");
  });

  it("explains a denied page without signing the person out", () => {
    auth.admin = {
      id: "2",
      email: "desk@clinic.test",
      full_name: "Front Desk",
      role: "receptionist",
      permissions: ["patients.view"],
    };
    const html = renderToStaticMarkup(
      <MemoryRouter>
        <AccessDenied />
      </MemoryRouter>,
    );
    expect(html).toContain("This page is not available");
    expect(html).toContain("Go to an available page");
    expect(html).toContain('href="/patients"');
  });
});

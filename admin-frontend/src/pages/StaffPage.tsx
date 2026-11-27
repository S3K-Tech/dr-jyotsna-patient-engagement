import { FormEvent, useEffect, useState } from "react";
import { PageHeader } from "../components/Layout";
import {
  DEFAULT_RECEPTIONIST_PERMISSIONS,
  PERMISSION_GROUPS,
  type PermissionGroup,
} from "../lib/access";
import { api, friendlyError } from "../services/api";

type StaffAccount = {
  id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  permissions: string[];
};

const EMPTY = {
  full_name: "",
  email: "",
  password: "",
  is_active: true,
  permissions: [...DEFAULT_RECEPTIONIST_PERMISSIONS],
};

export function StaffPage() {
  const [items, setItems] = useState<StaffAccount[]>([]);
  const [groups, setGroups] = useState<PermissionGroup[]>(PERMISSION_GROUPS);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<"" | "active" | "inactive">("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [editing, setEditing] = useState<StaffAccount | "new" | null>(null);

  function load(nextSearch = search, nextStatus = status) {
    const params = new URLSearchParams();
    if (nextSearch.trim()) params.set("search", nextSearch.trim());
    if (nextStatus) params.set("status", nextStatus);
    const query = params.toString();
    setLoading(true);
    api<{ items: StaffAccount[] }>(`/api/staff${query ? `?${query}` : ""}`)
      .then((body) => setItems(body.items))
      .catch((err: unknown) => setError(friendlyError(err, "Staff accounts could not be loaded.")))
      .finally(() => setLoading(false));
  }

  useEffect(() => {
    load();
    api<{ groups: PermissionGroup[] }>("/api/staff/permission-catalog")
      .then((body) => setGroups(body.groups))
      .catch(() => setGroups(PERMISSION_GROUPS));
    // The first list load uses the initial search and status.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div>
      <PageHeader
        title="Staff"
        action={
          <button className="primary" type="button" onClick={() => { setNotice(""); setError(""); setEditing("new"); }}>
            Add receptionist
          </button>
        }
      />
      <p className="mb-4 max-w-2xl text-sm text-ink/70">
        Receptionists sign in with their own email. You choose what each person can open. They cannot change these settings or your account.
      </p>
      {notice && <p className="mb-4 rounded-xl bg-emerald-50 px-4 py-3 text-sm text-emerald-950" role="status">{notice}</p>}
      {error && <p className="mb-4 text-sm text-clay" role="alert">{error}</p>}
      <form
        className="mb-4 flex flex-wrap items-center gap-2"
        role="search"
        onSubmit={(event) => {
          event.preventDefault();
          setError("");
          load();
        }}
      >
        <input
          aria-label="Search staff by name or email"
          className="max-w-xs"
          placeholder="Search name or email"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <select aria-label="Account status" value={status} onChange={(event) => setStatus(event.target.value as "" | "active" | "inactive")}>
          <option value="">All accounts</option>
          <option value="active">Active</option>
          <option value="inactive">Inactive</option>
        </select>
        <button className="secondary" type="submit">Search</button>
      </form>
      <div className="panel overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="text-ink/60">
            <tr>
              <th className="px-4 py-3">Name</th>
              <th>Email</th>
              <th>Status</th>
              <th>Access</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {items.map((person) => (
              <tr key={person.id} className="border-t border-line">
                <td className="px-4 py-3 font-medium">{person.full_name}</td>
                <td className="px-4 py-3">{person.email}</td>
                <td className="px-4 py-3">{person.is_active ? "Active" : "Inactive"}</td>
                <td className="px-4 py-3">{person.permissions.length} permissions</td>
                <td className="px-4 py-3 text-right">
                  <button className="underline" type="button" onClick={() => { setError(""); setEditing(person); }}>
                    Edit
                  </button>
                </td>
              </tr>
            ))}
            {!loading && items.length === 0 && (
              <tr>
                <td className="px-4 py-6 text-ink/60" colSpan={5}>No receptionist accounts match this search.</td>
              </tr>
            )}
            {loading && items.length === 0 && (
              <tr>
                <td className="px-4 py-6 text-ink/60" colSpan={5}>Loading staff…</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {editing && (
        <StaffEditor
          groups={groups}
          account={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={(message) => {
            setEditing(null);
            setNotice(message);
            load();
          }}
        />
      )}
    </div>
  );
}

function StaffEditor({
  account,
  groups,
  onClose,
  onSaved,
}: {
  account: StaffAccount | null;
  groups: PermissionGroup[];
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const [form, setForm] = useState(() =>
    account
      ? { full_name: account.full_name, email: account.email, password: "", is_active: account.is_active, permissions: [...account.permissions] }
      : EMPTY,
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  function toggle(key: string) {
    setForm((current) => ({
      ...current,
      permissions: current.permissions.includes(key)
        ? current.permissions.filter((item) => item !== key)
        : [...current.permissions, key],
    }));
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      if (account) {
        const body: Record<string, unknown> = {
          full_name: form.full_name,
          email: form.email,
          is_active: form.is_active,
          permissions: form.permissions,
        };
        if (form.password.trim()) body.password = form.password;
        await api(`/api/staff/${account.id}`, { method: "PATCH", body: JSON.stringify(body) });
        onSaved("Receptionist account updated.");
      } else {
        await api("/api/staff", {
          method: "POST",
          body: JSON.stringify({
            full_name: form.full_name,
            email: form.email,
            password: form.password,
            is_active: form.is_active,
            permissions: form.permissions,
          }),
        });
        onSaved("Receptionist account created.");
      }
    } catch (err) {
      setError(friendlyError(err, "The account could not be saved."));
      setSaving(false);
    }
  }

  return (
    <div className="fixed inset-0 z-20 grid place-items-center bg-ink/40 p-4" onClick={onClose}>
      <form
        className="panel max-h-[90vh] w-full max-w-2xl overflow-auto p-6"
        onClick={(event) => event.stopPropagation()}
        onSubmit={onSubmit}
      >
        <h2 className="font-display text-3xl">{account ? "Edit receptionist" : "New receptionist"}</h2>
        <p className="mt-2 text-sm text-ink/70">
          {account
            ? "Leave the password blank to keep the current one. The current password is never shown."
            : "Choose a password they will use to sign in. It is stored securely and is not shown again."}
        </p>
        {error && <p className="mt-3 text-sm text-clay" role="alert">{error}</p>}
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          <label className="block text-sm">
            Name
            <input className="mt-1" value={form.full_name} onChange={(event) => setForm({ ...form, full_name: event.target.value })} required />
          </label>
          <label className="block text-sm">
            Email
            <input className="mt-1" type="email" value={form.email} onChange={(event) => setForm({ ...form, email: event.target.value })} required />
          </label>
          <label className="block text-sm sm:col-span-2">
            {account ? "New password" : "Password"}
            <input
              className="mt-1"
              type="password"
              autoComplete="new-password"
              minLength={account ? undefined : 10}
              value={form.password}
              onChange={(event) => setForm({ ...form, password: event.target.value })}
              required={!account}
            />
          </label>
        </div>
        <label className="mt-4 flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={form.is_active}
            onChange={(event) => setForm({ ...form, is_active: event.target.checked })}
          />
          Account is active
        </label>
        <fieldset className="mt-5 space-y-4">
          <legend className="font-medium">What this receptionist can do</legend>
          {groups.map((group) => (
            <div key={group.name}>
              <p className="text-sm font-medium">{group.name}</p>
              <div className="mt-1 space-y-1">
                {group.permissions.map((permission) => (
                  <label key={permission.key} className="flex items-center gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={form.permissions.includes(permission.key)}
                      onChange={() => toggle(permission.key)}
                    />
                    {permission.label}
                  </label>
                ))}
              </div>
            </div>
          ))}
        </fieldset>
        <div className="mt-5 flex gap-2">
          <button className="primary" type="submit" disabled={saving} aria-busy={saving}>
            {saving ? "Saving…" : "Save"}
          </button>
          <button className="secondary" type="button" onClick={onClose}>Cancel</button>
        </div>
      </form>
    </div>
  );
}

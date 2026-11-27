import { Link } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";
import { firstAllowedPath } from "../lib/access";

export function AccessDenied() {
  const { admin, logout } = useAuth();
  const next = firstAllowedPath(admin);
  return (
    <div className="panel max-w-lg p-6">
      <h1 className="font-display text-3xl">This page is not available</h1>
      <p className="mt-3 text-sm text-ink/70">
        Your account does not include this part of the clinic desk. Ask the doctor if you need it.
      </p>
      <div className="mt-5 flex flex-wrap gap-3">
        {next && (
          <Link className="primary" to={next}>
            Go to an available page
          </Link>
        )}
        <button className="secondary" type="button" onClick={logout}>
          Sign out
        </button>
      </div>
    </div>
  );
}

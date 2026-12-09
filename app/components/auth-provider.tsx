"use client";

import {
  createContext,
  FormEvent,
  ReactNode,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import type {Session, SupabaseClient} from "@supabase/supabase-js";
import {appApiPath} from "../lib/app-path";
import {getSupabaseBrowserClient} from "../lib/supabase-browser";

type Organization = {
  id: string;
  name: string;
  role: "owner" | "member";
};

type AuthContextValue = {
  userEmail: string;
  organizations: Organization[];
  organizationId: string;
  setOrganizationId: (id: string) => void;
  signOut: () => Promise<void>;
  authorizedFetch: (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;
};

const AuthContext = createContext<AuthContextValue | null>(null);

function isOrganizationList(value: unknown): value is {organizations: Organization[]} {
  if (typeof value !== "object" || value === null) return false;
  const organizations = (value as {organizations?: unknown}).organizations;
  return Array.isArray(organizations) && organizations.every((organization) =>
    typeof organization === "object"
    && organization !== null
    && typeof (organization as Organization).id === "string"
    && typeof (organization as Organization).name === "string"
    && ((organization as Organization).role === "owner"
      || (organization as Organization).role === "member")
  );
}

function AuthNotice({title, message}: {title: string; message: string}) {
  return (
    <main className="auth-page">
      <section className="auth-card" aria-labelledby="auth-notice-title">
        <p className="auth-eyebrow">HOVIDOUGHSWAY</p>
        <h1 id="auth-notice-title">{title}</h1>
        <p className="muted">{message}</p>
      </section>
    </main>
  );
}

function SignInPanel({
  client,
}: {
  client: SupabaseClient | null;
}) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!client) return;
    setBusy(true);
    setError("");
    try {
      const {error: signInError} = await client.auth.signInWithPassword({
        email: email.trim(),
        password,
      });
      if (signInError) {
        setError("Sign-in failed. Check your details or confirm your account has been provisioned.");
      }
    } catch {
      setError("Sign-in failed. Check your details or confirm your account has been provisioned.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-page">
      <section className="auth-card" aria-labelledby="sign-in-title">
        <p className="auth-eyebrow">HOVIDOUGHSWAY</p>
        <h1 id="sign-in-title">Sign in</h1>
        <p className="muted">
          Use the account provisioned for your business. This app does not offer public sign-up.
        </p>
        <form className="auth-form" onSubmit={handleSubmit}>
          <label className="scanner-field">
            Email
            <input
              type="email"
              name="email"
              autoComplete="username"
              required
              maxLength={320}
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </label>
          <label className="scanner-field">
            Password
            <input
              type="password"
              name="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </label>
          {error && <p className="auth-error" role="alert">{error}</p>}
          <button className="cta auth-submit" type="submit" disabled={busy || !client}>
            {busy ? "Signing in…" : "Sign in"}
          </button>
        </form>
      </section>
    </main>
  );
}

export function AuthProvider({children}: {children: ReactNode}) {
  const [client, setClient] = useState<SupabaseClient | null>(null);
  const [session, setSession] = useState<Session | null>(null);
  const [authReady, setAuthReady] = useState(false);
  const [configurationError, setConfigurationError] = useState("");
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [organizationsLoading, setOrganizationsLoading] = useState(true);
  const [organizationsError, setOrganizationsError] = useState("");
  const [organizationId, setOrganizationId] = useState("");
  const [organizationAttempt, setOrganizationAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    let supabase: SupabaseClient;
    try {
      supabase = getSupabaseBrowserClient();
      setClient(supabase);
    } catch (error) {
      setConfigurationError(
        error instanceof Error ? error.message : "Supabase sign-in is not configured.",
      );
      setAuthReady(true);
      return;
    }

    const {data: {subscription}} = supabase.auth.onAuthStateChange((_event, nextSession) => {
      if (!active) return;
      setSession(nextSession);
      setOrganizationsLoading(Boolean(nextSession));
      setOrganizationId("");
      setOrganizations([]);
      setOrganizationsError("");
    });
    void supabase.auth.getSession().then(({data, error}) => {
      if (!active) return;
      if (error) setConfigurationError("The saved sign-in session could not be loaded.");
      setSession(data.session);
      setAuthReady(true);
    });

    return () => {
      active = false;
      subscription.unsubscribe();
    };
  }, []);

  useEffect(() => {
    if (!client || !session?.access_token) {
      setOrganizations([]);
      setOrganizationsLoading(false);
      setOrganizationId("");
      return;
    }

    let active = true;
    setOrganizationsLoading(true);
    setOrganizationsError("");
    void fetch(appApiPath("auth/organizations"), {
      cache: "no-store",
      headers: {Authorization: `Bearer ${session.access_token}`},
    }).then(async (response) => {
      const payload: unknown = await response.json().catch(() => null);
      if (!response.ok) {
        if (response.status === 401) {
          void client.auth.signOut({scope: "local"});
        }
        const detail = typeof payload === "object" && payload !== null
          ? (payload as {detail?: unknown}).detail
          : null;
        throw new Error(typeof detail === "string"
          ? detail
          : "Organization access could not be verified.");
      }
      if (!isOrganizationList(payload)) {
        throw new Error("The organization access response was invalid.");
      }
      if (active) {
        setOrganizations(payload.organizations);
        setOrganizationId((current) =>
          payload.organizations.some((organization) => organization.id === current)
            ? current
            : payload.organizations.length === 1
              ? payload.organizations[0].id
              : ""
        );
      }
    }).catch((error: unknown) => {
      if (active) {
        setOrganizations([]);
        setOrganizationId("");
        setOrganizationsError(
          error instanceof Error ? error.message : "Organization access could not be verified.",
        );
      }
    }).finally(() => {
      if (active) setOrganizationsLoading(false);
    });
    return () => {
      active = false;
    };
  }, [client, session?.access_token, organizationAttempt]);

  const signOut = useCallback(async () => {
    try {
      if (client) await client.auth.signOut({scope: "local"});
    } catch {
      // Clear local access even if the remote logout request fails.
    } finally {
      setSession(null);
      setOrganizations([]);
      setOrganizationId("");
    }
  }, [client]);

  const effectiveOrganizationId = organizationId
    || (organizations.length === 1 ? organizations[0].id : "");

  const authorizedFetch = useCallback(async (
    input: RequestInfo | URL,
    init: RequestInit = {},
  ) => {
    const accessToken = session?.access_token;
    if (!accessToken || !effectiveOrganizationId) {
      throw new Error("A valid session and authorized organization are required.");
    }
    const headers = new Headers(init.headers);
    headers.set("Authorization", `Bearer ${accessToken}`);
    headers.set("X-Organization-ID", effectiveOrganizationId);
    const response = await fetch(input, {
      ...init,
      headers,
      cache: "no-store",
    });
    if (response.status === 401) {
      await signOut();
    }
    return response;
  }, [effectiveOrganizationId, session?.access_token, signOut]);

  const contextValue = useMemo<AuthContextValue>(() => ({
    userEmail: session?.user.email ?? "",
    organizations,
    organizationId: effectiveOrganizationId,
    setOrganizationId,
    signOut,
    authorizedFetch,
  }), [authorizedFetch, effectiveOrganizationId, organizations, session?.user.email, signOut]);

  let content: ReactNode;
  if (!authReady) {
    content = <AuthNotice title="Checking session" message="Verifying the saved sign-in session…" />;
  } else if (configurationError) {
    content = <AuthNotice title="Sign-in unavailable" message={configurationError} />;
  } else if (!session) {
    content = <SignInPanel client={client} />;
  } else if (organizationsLoading) {
    content = <AuthNotice title="Checking business access" message="Loading authorized organizations…" />;
  } else if (organizationsError) {
    content = (
      <main className="auth-page">
        <section className="auth-card" aria-labelledby="access-error-title">
          <p className="auth-eyebrow">HOVIDOUGHSWAY</p>
          <h1 id="access-error-title">Business access unavailable</h1>
          <p className="muted">{organizationsError}</p>
          <div className="auth-actions">
            <button
              className="cta auth-submit"
              type="button"
              onClick={() => setOrganizationAttempt((attempt) => attempt + 1)}
            >
              Try again
            </button>
            <button className="auth-secondary" type="button" onClick={() => void signOut()}>
              Sign out
            </button>
          </div>
        </section>
      </main>
    );
  } else if (organizations.length === 0) {
    content = (
      <main className="auth-page">
        <section className="auth-card" aria-labelledby="no-org-title">
          <p className="auth-eyebrow">HOVIDOUGHSWAY</p>
          <h1 id="no-org-title">No business access assigned</h1>
          <p className="muted">
            Your account is signed in, but it is not linked to a business. Ask the project owner
            to verify your account and provision an organization membership.
          </p>
          <button className="auth-secondary" type="button" onClick={() => void signOut()}>
            Sign out
          </button>
        </section>
      </main>
    );
  } else if (!effectiveOrganizationId) {
    content = (
      <main className="auth-page">
        <section className="auth-card" aria-labelledby="choose-org-title">
          <p className="auth-eyebrow">HOVIDOUGHSWAY</p>
          <h1 id="choose-org-title">Choose a business</h1>
          <p className="muted">Only organizations linked to your verified account are listed.</p>
          <label className="scanner-field">
            Organization
            <select
              value={organizationId}
              onChange={(event) => setOrganizationId(event.target.value)}
            >
              <option value="">Select an organization</option>
              {organizations.map((organization) => (
                <option key={organization.id} value={organization.id}>
                  {organization.name}
                </option>
              ))}
            </select>
          </label>
          <button className="auth-secondary" type="button" onClick={() => void signOut()}>
            Sign out
          </button>
        </section>
      </main>
    );
  } else {
    const selectedOrganization = organizations.find(
      (organization) => organization.id === effectiveOrganizationId,
    );
    content = (
      <>
        <div className="session-bar">
          <div className="session-identity">
            <strong>{session.user.email ?? "Signed in"}</strong>
            <span>{selectedOrganization?.name ?? "Authorized business"}</span>
          </div>
          <div className="session-controls">
            {organizations.length > 1 && (
              <label className="session-org-picker">
                <span className="sr-only">Active organization</span>
                <select
                  aria-label="Active organization"
                  value={effectiveOrganizationId}
                  onChange={(event) => setOrganizationId(event.target.value)}
                >
                  {organizations.map((organization) => (
                    <option key={organization.id} value={organization.id}>
                      {organization.name}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <button className="auth-secondary" type="button" onClick={() => void signOut()}>
              Sign out
            </button>
          </div>
        </div>
        <div key={`${session.user.id}:${effectiveOrganizationId}`}>
          {children}
        </div>
      </>
    );
  }

  return <AuthContext.Provider value={contextValue}>{content}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside AuthProvider.");
  return value;
}

export function useAuthorizedFetch() {
  return useAuth().authorizedFetch;
}

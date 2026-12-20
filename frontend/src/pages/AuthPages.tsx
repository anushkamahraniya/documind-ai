import { AlertCircle, PlayCircle } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { Logo } from "../components/Logo";
import { Button, Input, Label, Spinner } from "../components/ui";
import { useAuth } from "../context/AuthContext";
import { errorMessage } from "../lib/api";

function AuthShell({ title, subtitle, children, footer }: { title: string; subtitle: string; children: ReactNode; footer: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col bg-slate-50/70">
      <div className="px-6 py-5">
        <Logo />
      </div>
      <div className="flex flex-1 items-start justify-center px-4 pt-8 pb-16 sm:pt-16">
        <div className="w-full max-w-[400px]">
          <div className="rounded-2xl border border-slate-200 bg-white p-7 shadow-lift">
            <h1 className="text-xl font-semibold tracking-tight text-ink-900">{title}</h1>
            <p className="mt-1 text-sm text-ink-500">{subtitle}</p>
            <div className="mt-6">{children}</div>
          </div>
          <p className="mt-5 text-center text-sm text-ink-500">{footer}</p>
        </div>
      </div>
    </div>
  );
}

function FormError({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <div className="mb-4 flex items-start gap-2 rounded-lg bg-rose-50 px-3 py-2.5 text-sm text-rose-700 ring-1 ring-rose-100 ring-inset">
      <AlertCircle className="mt-0.5 size-4 shrink-0" /> {message}
    </div>
  );
}

function DemoButton() {
  return (
    <>
      <div className="my-5 flex items-center gap-3 text-xs text-ink-400">
        <span className="h-px flex-1 bg-slate-200" /> or <span className="h-px flex-1 bg-slate-200" />
      </div>
      <Link
        to="/demo"
        className="flex h-10 w-full items-center justify-center gap-2 rounded-lg border border-slate-200 text-sm font-medium text-ink-800 shadow-card transition hover:bg-slate-50"
      >
        <PlayCircle className="size-4 text-brand-600" /> Try the demo without an account
      </Link>
    </>
  );
}

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(email, password);
      navigate((location.state as { from?: string } | null)?.from ?? "/app", { replace: true });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell title="Welcome back" subtitle="Log in to your DocuMind workspace." footer={<>New here? <Link to="/register" className="font-medium text-brand-600 hover:text-brand-700">Create an account</Link></>}>
      <form onSubmit={submit} className="space-y-4">
        <FormError message={error} />
        <div>
          <Label htmlFor="email">Email</Label>
          <Input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </div>
        <div>
          <Label htmlFor="password">Password</Label>
          <Input id="password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </div>
        <Button type="submit" className="w-full" loading={busy}>
          Log in
        </Button>
      </form>
      <DemoButton />
    </AuthShell>
  );
}

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (password.length < 8) return setError("Use at least 8 characters for your password.");
    setBusy(true);
    setError(null);
    try {
      await register(email, name, password);
      navigate("/app", { replace: true });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthShell title="Create your workspace" subtitle="Your documents stay private to your account." footer={<>Already have an account? <Link to="/login" className="font-medium text-brand-600 hover:text-brand-700">Log in</Link></>}>
      <form onSubmit={submit} className="space-y-4">
        <FormError message={error} />
        <div>
          <Label htmlFor="name">Name</Label>
          <Input id="name" autoComplete="name" required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <div>
          <Label htmlFor="email">Email</Label>
          <Input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </div>
        <div>
          <Label htmlFor="password">Password</Label>
          <Input id="password" type="password" autoComplete="new-password" required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} />
          <p className="mt-1.5 text-xs text-ink-400">At least 8 characters.</p>
        </div>
        <Button type="submit" className="w-full" loading={busy}>
          Create account
        </Button>
      </form>
      <DemoButton />
    </AuthShell>
  );
}

/** /demo: creates a private, temporary demo workspace and opens it. */
export function DemoPage() {
  const { startDemo } = useAuth();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return; // StrictMode runs effects twice in development
    started.current = true;
    startDemo()
      .then(() => navigate("/app?welcome=demo", { replace: true }))
      .catch((err) => setError(errorMessage(err)));
  }, [startDemo, navigate]);

  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 bg-slate-50/70 px-6 text-center">
      {error ? (
        <>
          <p className="max-w-md text-sm text-rose-700">{error}</p>
          <Link to="/" className="text-sm font-medium text-brand-600">Back to home</Link>
        </>
      ) : (
        <>
          <Spinner className="size-6" />
          <div>
            <p className="font-medium text-ink-900">Preparing your demo workspace</p>
            <p className="mt-1 text-sm text-ink-500">Loading sample documents into a private, temporary account…</p>
          </div>
        </>
      )}
    </div>
  );
}

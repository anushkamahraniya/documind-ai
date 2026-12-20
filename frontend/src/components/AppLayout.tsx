import {
  FileText,
  FolderOpen,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  ScanSearch,
  Settings,
  Sparkles,
  X,
} from "lucide-react";
import { useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router";
import { useAuth } from "../context/AuthContext";
import { useSystemStatus } from "../lib/hooks";
import type { SystemStatus } from "../lib/types";
import { Logo } from "./Logo";
import { cn } from "./ui";

const NAV = [
  { to: "/app/chat", label: "Chat", icon: MessageSquare },
  { to: "/app/documents", label: "Documents", icon: FileText },
  { to: "/app/collections", label: "Collections", icon: FolderOpen },
  { to: "/app/search", label: "Search", icon: ScanSearch },
  { to: "/app/analysis", label: "Analysis", icon: Sparkles },
  { to: "/app", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/app/settings", label: "Settings", icon: Settings },
];

function ModelIndicator({ status }: { status: SystemStatus | null }) {
  if (!status) return null;
  const llm = status.components.find((c) => c.name === "Language model");
  const embed = status.components.find((c) => c.name === "Embedding model");
  const loading = status.components.some((c) => c.status === "loading");
  const broken = embed?.status === "error" || llm?.status === "error" || llm?.status === "disabled";
  const [dot, text] = broken
    ? ["bg-amber-500", "Some features unavailable"]
    : loading
      ? ["bg-brand-500 animate-pulse", "Starting up…"]
      : ["bg-emerald-500", "Ready"];
  return (
    <Link to="/app/settings" className="flex items-center gap-2 rounded-lg px-3 py-2 text-xs text-ink-500 transition hover:bg-slate-100">
      <span className={cn("size-2 rounded-full", dot)} />
      {text}
    </Link>
  );
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const status = useSystemStatus();

  return (
    <div className="flex h-full flex-col">
      <div className="flex h-16 items-center px-5">
        <Logo to="/app" />
      </div>
      <nav className="flex-1 space-y-0.5 px-3 py-2">
        {NAV.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={onNavigate}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
                isActive ? "bg-brand-50 text-brand-700" : "text-ink-600 hover:bg-slate-100 hover:text-ink-900",
              )
            }
          >
            <Icon className="size-4" />
            {label}
          </NavLink>
        ))}
      </nav>
      <div className="space-y-1 border-t border-slate-200/80 p-3">
        <ModelIndicator status={status} />
        <div className="flex items-center gap-3 rounded-lg px-3 py-2">
          <span className="flex size-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-brand-500 to-violet-accent text-xs font-semibold text-white">
            {user?.name.slice(0, 1).toUpperCase()}
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-sm font-medium text-ink-900">{user?.name}</p>
            <p className="truncate text-xs text-ink-500">{user?.is_demo ? "Demo workspace" : user?.email}</p>
          </div>
          <button
            onClick={() => {
              logout();
              navigate("/");
            }}
            className="rounded-md p-1.5 text-ink-400 transition hover:bg-slate-100 hover:text-ink-800"
            aria-label="Log out"
            title="Log out"
          >
            <LogOut className="size-4" />
          </button>
        </div>
      </div>
    </div>
  );
}

export function AppLayout() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const { user } = useAuth();
  // Chat fills the screen and handles its own scrolling.
  const fullBleed = useLocation().pathname.startsWith("/app/chat");

  return (
    <div className={cn("bg-slate-50/70", fullBleed ? "h-dvh overflow-hidden" : "min-h-screen")}>
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-60 border-r border-slate-200/80 bg-white lg:block">
        <Sidebar />
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 animate-fade-in bg-ink-950/30" onClick={() => setMobileOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-64 animate-slide-up bg-white shadow-pop">
            <button className="absolute top-4 right-3 rounded-md p-1.5 text-ink-500" onClick={() => setMobileOpen(false)} aria-label="Close menu">
              <X className="size-5" />
            </button>
            <Sidebar onNavigate={() => setMobileOpen(false)} />
          </aside>
        </div>
      )}

      <div className={cn("lg:pl-60", fullBleed && "flex h-dvh flex-col overflow-hidden")}>
        <header className="sticky top-0 z-20 flex h-14 shrink-0 items-center gap-3 border-b border-slate-200/80 bg-white/90 px-4 backdrop-blur lg:hidden">
          <button onClick={() => setMobileOpen(true)} className="rounded-md p-1.5 text-ink-700" aria-label="Open menu">
            <Menu className="size-5" />
          </button>
          <Logo to="/app" />
        </header>
        {user?.is_demo && (
          <div className="border-b border-brand-100 bg-brand-50/70 px-4 py-2 text-center text-xs text-brand-800">
            You're in a temporary demo workspace with sample documents. It's private to you and is deleted after 24 hours.{" "}
            <Link to="/register" className="font-semibold underline-offset-2 hover:underline">Create an account</Link> to keep your work.
          </div>
        )}
        {fullBleed ? (
          <main className="min-h-0 flex-1">
            <Outlet />
          </main>
        ) : (
          <main className="mx-auto w-full max-w-7xl px-4 py-6 sm:px-6 lg:px-8 lg:py-8 2xl:px-10">
            <Outlet />
          </main>
        )}
      </div>
    </div>
  );
}

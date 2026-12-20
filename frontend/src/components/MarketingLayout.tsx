import { Menu, X } from "lucide-react";
import { useState, type ReactNode } from "react";
import { NavLink } from "react-router";
import { useAuth } from "../context/AuthContext";
import { Logo } from "./Logo";
import { ButtonLink, CONTAINER, cn } from "./ui";

const NAV = [
  { label: "Home", to: "/" },
  { label: "Features", to: "/#features" },
  { label: "About", to: "/about" },
];

function Navbar() {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);

  return (
    <header className="sticky top-0 z-40 border-b border-slate-200/70 bg-white/85 backdrop-blur-md">
      <div className={cn(CONTAINER, "flex h-16 items-center justify-between gap-6")}>
        <Logo />
        <nav className="hidden items-center gap-0.5 md:flex lg:gap-1">
          {NAV.map((item) =>
            item.to.includes("#") ? (
              <a key={item.label} href={item.to} className="rounded-md px-3 py-2 text-sm text-ink-600 transition hover:text-ink-900">
                {item.label}
              </a>
            ) : (
              <NavLink
                key={item.label}
                to={item.to}
                end
                className={({ isActive }) =>
                  cn("rounded-md px-3 py-2 text-sm transition hover:text-ink-900", isActive ? "text-ink-900" : "text-ink-600")
                }
              >
                {item.label}
              </NavLink>
            ),
          )}
        </nav>
        <div className="hidden items-center gap-2 md:flex">
          {user ? (
            <ButtonLink to="/app">Open workspace</ButtonLink>
          ) : (
            <>
              <ButtonLink to="/login" variant="ghost">
                Log in
              </ButtonLink>
              <ButtonLink to="/register">Get Started</ButtonLink>
            </>
          )}
        </div>
        <button className="rounded-md p-2 text-ink-700 md:hidden" onClick={() => setOpen(!open)} aria-label="Toggle menu">
          {open ? <X className="size-5" /> : <Menu className="size-5" />}
        </button>
      </div>
      {open && (
        <div className="max-h-[calc(100dvh-4rem)] animate-fade-in overflow-y-auto border-t border-slate-100 bg-white px-5 py-3 sm:px-8 md:hidden">
          <nav className="flex flex-col">
            {NAV.map((item) => (
              <a key={item.label} href={item.to} onClick={() => setOpen(false)} className="rounded-md px-2 py-2.5 text-sm text-ink-700">
                {item.label}
              </a>
            ))}
          </nav>
          <div className="mt-3 flex gap-2 border-t border-slate-100 pt-3">
            {user ? (
              <ButtonLink to="/app" className="flex-1">Open workspace</ButtonLink>
            ) : (
              <>
                <ButtonLink to="/login" variant="secondary" className="flex-1">Log in</ButtonLink>
                <ButtonLink to="/register" className="flex-1">Get Started</ButtonLink>
              </>
            )}
          </div>
        </div>
      )}
    </header>
  );
}

function Footer() {
  return (
    <footer className="border-t border-slate-200 bg-slate-50/60">
      <div className={cn(CONTAINER, "py-8")}>
        <Logo />
      </div>
      <div className="border-t border-slate-200 px-5 py-5 text-center text-xs text-ink-400">
        DocuMind AI · Open-source models, running locally. Your documents are never used for training.
      </div>
    </footer>
  );
}

export function MarketingLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen flex-col">
      <Navbar />
      <main className="flex-1">{children}</main>
      <Footer />
    </div>
  );
}

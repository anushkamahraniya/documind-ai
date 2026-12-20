import { Link } from "react-router";

export function LogoMark({ className = "size-7" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden="true">
      <rect width="32" height="32" rx="8" className="fill-brand-600" />
      <path d="M10 8h7.5a7.5 7.5 0 0 1 0 15H10z" fill="none" stroke="#fff" strokeWidth="2.6" strokeLinejoin="round" />
      <circle cx="17" cy="15.5" r="2.6" fill="#ffffff" />
    </svg>
  );
}

export function Logo({ to = "/" }: { to?: string }) {
  return (
    <Link to={to} className="flex items-center gap-2.5" aria-label="DocuMind AI home">
      <LogoMark />
      <span className="text-[15px] font-semibold tracking-tight text-ink-900">
        DocuMind <span className="text-brand-600">AI</span>
      </span>
    </Link>
  );
}

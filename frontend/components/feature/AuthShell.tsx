import Link from "next/link";

/** Centered card layout shared by /login and /signup (02_AppFlow §4.2-4.3). */
export function AuthShell({
  title,
  subtitle,
  children,
  footer,
}: {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
  footer?: React.ReactNode;
}) {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center bg-bg px-4 py-10">
      <div className="w-full max-w-[400px]">
        <Link
          href="/"
          className="mb-8 block text-center text-h2 font-bold text-brand-orange"
        >
          GigPilot
        </Link>
        <div className="rounded-lg border border-border bg-surface p-6 shadow-e1">
          <h1 className="text-h2 text-text">{title}</h1>
          {subtitle && (
            <p className="mt-1 text-small text-text-muted">{subtitle}</p>
          )}
          <div className="mt-6">{children}</div>
        </div>
        {footer && (
          <p className="mt-4 text-center text-small text-text-muted">{footer}</p>
        )}
      </div>
    </main>
  );
}

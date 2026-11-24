import type { LucideIcon } from "lucide-react";
import { Inbox } from "lucide-react";

export interface EmptyStateProps {
  icon?: LucideIcon;
  title: string;
  description?: string;
  action?: React.ReactNode;
}

/** Centered empty state: icon + h3 title + muted description + one CTA (§5.8). */
export function EmptyState({
  icon: Icon = Inbox,
  title,
  description,
  action,
}: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 rounded-md border border-dashed border-border bg-surface px-6 py-12 text-center">
      <Icon className="h-8 w-8 text-text-muted" aria-hidden />
      <h3 className="text-h3 text-text">{title}</h3>
      {description && (
        <p className="max-w-[46ch] text-small text-text-muted">{description}</p>
      )}
      {action && <div className="mt-1">{action}</div>}
    </div>
  );
}

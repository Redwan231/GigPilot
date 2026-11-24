import { cn } from "@/lib/utils";

export interface CardProps extends React.HTMLAttributes<HTMLDivElement> {
  /** Clickable cards get an accent hover border + pointer (§5.4). */
  interactive?: boolean;
}

export function Card({ interactive, className, ...props }: CardProps) {
  return (
    <div
      className={cn(
        "rounded-md border border-border bg-surface p-4 shadow-e1 sm:p-6",
        interactive &&
          "cursor-pointer transition-colors hover:border-[color-mix(in_srgb,var(--accent)_40%,transparent)]",
        className,
      )}
      {...props}
    />
  );
}

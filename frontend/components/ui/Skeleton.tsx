import { cn } from "@/lib/utils";

/** Shimmer block matching final element dimensions (§5.7). */
export function Skeleton({
  className,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn("gp-shimmer rounded-sm", className)}
      aria-hidden
      {...props}
    />
  );
}

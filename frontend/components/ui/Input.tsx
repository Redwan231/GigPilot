"use client";

import { forwardRef, useId } from "react";
import { cn } from "@/lib/utils";

export interface InputProps
  extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  /** Visually hide the label but keep it for screen readers (§5.2). */
  hideLabel?: boolean;
  error?: string;
  helper?: string;
}

export const fieldBase =
  "w-full rounded-sm bg-surface border border-border text-text text-body px-3 py-2 " +
  "placeholder:text-text-muted transition-colors " +
  "focus-visible:outline-none focus:border-accent focus:ring-2 focus:ring-[var(--ring)] " +
  "disabled:bg-surface-2 disabled:opacity-60";

export const Input = forwardRef<HTMLInputElement, InputProps>(
  ({ label, hideLabel, error, helper, className, id, ...props }, ref) => {
    const autoId = useId();
    const inputId = id ?? autoId;
    const describedBy = error
      ? `${inputId}-error`
      : helper
        ? `${inputId}-helper`
        : undefined;
    return (
      <div className="flex w-full flex-col gap-1.5">
        {label && (
          <label
            htmlFor={inputId}
            className={cn(
              "text-small font-medium text-text",
              hideLabel && "sr-only",
            )}
          >
            {label}
          </label>
        )}
        <input
          ref={ref}
          id={inputId}
          className={cn(fieldBase, error && "border-danger focus:border-danger", className)}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy}
          {...props}
        />
        {error ? (
          <p id={`${inputId}-error`} className="text-small text-danger">
            {error}
          </p>
        ) : helper ? (
          <p id={`${inputId}-helper`} className="text-small text-text-muted">
            {helper}
          </p>
        ) : null}
      </div>
    );
  },
);
Input.displayName = "Input";

"use client";

import { useId, useState } from "react";
import { X } from "lucide-react";
import { cn } from "@/lib/utils";

/** Tag/chip input for skills (02_AppFlow §4.4 step 1). Enter or comma adds. */
export function TagInput({
  label,
  value,
  onChange,
  placeholder = "Type a skill and press Enter",
  error,
  helper,
  max = 50,
}: {
  label: string;
  value: string[];
  onChange: (next: string[]) => void;
  placeholder?: string;
  error?: string;
  helper?: string;
  max?: number;
}) {
  const [draft, setDraft] = useState("");
  const id = useId();

  const add = (raw: string) => {
    const t = raw.trim();
    if (!t) return;
    if (value.some((v) => v.toLowerCase() === t.toLowerCase())) {
      setDraft("");
      return;
    }
    if (value.length >= max) return;
    onChange([...value, t]);
    setDraft("");
  };

  const remove = (i: number) => onChange(value.filter((_, idx) => idx !== i));

  return (
    <div className="flex w-full flex-col gap-1.5">
      <label htmlFor={id} className="text-small font-medium text-text">
        {label}
      </label>
      <div
        className={cn(
          "flex flex-wrap gap-1.5 rounded-sm border border-border bg-surface p-2 focus-within:border-accent focus-within:ring-2 focus-within:ring-[var(--ring)]",
          error && "border-danger",
        )}
      >
        {value.map((tag, i) => (
          <span
            key={`${tag}-${i}`}
            className="inline-flex items-center gap-1 rounded-full bg-accent-tint px-2 py-0.5 text-small text-text"
          >
            {tag}
            <button
              type="button"
              onClick={() => remove(i)}
              aria-label={`Remove ${tag}`}
              className="text-text-muted hover:text-text"
            >
              <X className="h-3 w-3" aria-hidden />
            </button>
          </span>
        ))}
        <input
          id={id}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" || e.key === ",") {
              e.preventDefault();
              add(draft);
            } else if (e.key === "Backspace" && !draft && value.length) {
              remove(value.length - 1);
            }
          }}
          onBlur={() => add(draft)}
          placeholder={value.length === 0 ? placeholder : ""}
          className="min-w-[8rem] flex-1 bg-transparent px-1 text-body text-text outline-none placeholder:text-text-muted"
          aria-invalid={error ? true : undefined}
        />
      </div>
      {error ? (
        <p className="text-small text-danger">{error}</p>
      ) : helper ? (
        <p className="text-small text-text-muted">{helper}</p>
      ) : null}
    </div>
  );
}

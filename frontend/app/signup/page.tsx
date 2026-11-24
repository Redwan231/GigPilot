"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { AuthShell } from "@/components/feature/AuthShell";
import { Button, Input } from "@/components/ui";
import { useAuth } from "@/lib/auth/context";
import { ApiError } from "@/lib/api/client";
import { signupSchema, type SignupValues } from "@/lib/auth/schemas";

/** Password strength meter (02_AppFlow §4.2). */
function strength(pw: string): { score: number; label: string } {
  let score = 0;
  if (pw.length >= 8) score++;
  if (/\d/.test(pw)) score++;
  if (/[A-Z]/.test(pw)) score++;
  if (/[^A-Za-z0-9]/.test(pw)) score++;
  const labels = ["Too weak", "Weak", "Okay", "Good", "Strong"];
  return { score, label: labels[score] };
}

export default function SignupPage() {
  const { signup } = useAuth();
  const router = useRouter();
  const [emailExists, setEmailExists] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<SignupValues>({
    resolver: zodResolver(signupSchema),
    mode: "onBlur",
  });

  const pw = watch("password") ?? "";
  const meter = strength(pw);

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    setEmailExists(false);
    try {
      await signup(values.email, values.password);
      router.replace("/onboarding");
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        setEmailExists(true);
      } else if (e instanceof ApiError && e.status === 422) {
        setFormError("Please check your details and try again.");
      } else {
        setFormError("Something went wrong. Please try again.");
      }
    }
  });

  return (
    <AuthShell
      title="Create your account"
      subtitle="Start discovering jobs and drafting in your voice."
      footer={
        <>
          Already have an account?{" "}
          <Link href="/login" className="text-accent hover:underline">
            Log in
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} className="flex flex-col gap-4" noValidate>
        <Input
          label="Email"
          type="email"
          autoComplete="email"
          error={errors.email?.message}
          {...register("email")}
        />
        {emailExists && (
          <p role="alert" className="-mt-2 text-small text-danger">
            An account with this email already exists.{" "}
            <Link href="/login" className="text-accent hover:underline">
              Log in?
            </Link>
          </p>
        )}
        <div>
          <Input
            label="Password"
            type="password"
            autoComplete="new-password"
            error={errors.password?.message}
            {...register("password")}
          />
          {pw.length > 0 && (
            <div className="mt-1.5 flex items-center gap-2" aria-hidden>
              <div className="flex h-1 flex-1 gap-1">
                {[0, 1, 2, 3].map((i) => (
                  <span
                    key={i}
                    className={
                      "h-full flex-1 rounded-full " +
                      (i < meter.score ? "bg-accent" : "bg-surface-2")
                    }
                  />
                ))}
              </div>
              <span className="text-caption text-text-muted">{meter.label}</span>
            </div>
          )}
        </div>
        <Input
          label="Confirm password"
          type="password"
          autoComplete="new-password"
          error={errors.confirm?.message}
          {...register("confirm")}
        />
        {formError && (
          <p role="alert" className="text-small text-danger">
            {formError}
          </p>
        )}
        <Button type="submit" loading={isSubmitting} className="mt-1 w-full">
          Create account
        </Button>
      </form>
    </AuthShell>
  );
}

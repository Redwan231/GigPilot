"use client";

import { Suspense, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { AuthShell } from "@/components/feature/AuthShell";
import { Button, Input } from "@/components/ui";
import { useAuth } from "@/lib/auth/context";
import { ApiError } from "@/lib/api/client";
import { loginSchema, type LoginValues } from "@/lib/auth/schemas";

function LoginForm() {
  const { login } = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const next = params.get("next");
  const expired = params.get("expired") === "1";
  const [formError, setFormError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginValues>({ resolver: zodResolver(loginSchema) });

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null);
    try {
      const user = await login(values.email, values.password);
      if (!user.profile_complete) {
        router.replace("/onboarding");
      } else {
        router.replace(next && next.startsWith("/") ? next : "/app");
      }
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        setFormError("Email or password is incorrect.");
      } else {
        setFormError("Something went wrong. Please try again.");
      }
    }
  });

  return (
    <AuthShell
      title="Welcome back"
      subtitle="Log in to your GigPilot co-pilot."
      footer={
        <>
          New here?{" "}
          <Link href="/signup" className="text-accent hover:underline">
            Create an account
          </Link>
        </>
      }
    >
      {expired && (
        <p
          role="status"
          className="mb-4 rounded-sm bg-warn-tint px-3 py-2 text-small text-warn"
        >
          Your session expired — please log in again.
        </p>
      )}
      <form onSubmit={onSubmit} className="flex flex-col gap-4" noValidate>
        <Input
          label="Email"
          type="email"
          autoComplete="email"
          error={errors.email?.message}
          {...register("email")}
        />
        <Input
          label="Password"
          type="password"
          autoComplete="current-password"
          error={errors.password?.message}
          {...register("password")}
        />
        {formError && (
          <p role="alert" className="text-small text-danger">
            {formError}
          </p>
        )}
        <Button type="submit" loading={isSubmitting} className="mt-1 w-full">
          Log in
        </Button>
      </form>
    </AuthShell>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginForm />
    </Suspense>
  );
}

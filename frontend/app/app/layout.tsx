"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth/context";
import { AppShell } from "@/components/feature/AppShell";
import { Skeleton } from "@/components/ui";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (loading) return;
    if (!user) {
      router.replace("/login");
    } else if (!user.profile_complete) {
      router.replace("/onboarding");
    }
  }, [loading, user, router]);

  // While hydrating or redirecting, show a minimal shell skeleton.
  if (loading || !user || !user.profile_complete) {
    return (
      <div className="min-h-screen bg-bg p-6">
        <Skeleton className="mx-auto h-8 w-40" />
      </div>
    );
  }

  return <AppShell>{children}</AppShell>;
}

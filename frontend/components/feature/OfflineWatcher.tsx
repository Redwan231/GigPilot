"use client";

import { useEffect, useState } from "react";
import { WifiOff } from "lucide-react";
import { useToast } from "@/components/ui";

/**
 * Global offline handling (02_AppFlow §2): on network loss, toast
 * "You're offline — changes aren't saved" and show a persistent banner.
 * Online status is also exposed via a data attribute for forms to read.
 */
export function OfflineWatcher() {
  const { toast } = useToast();
  const [offline, setOffline] = useState(false);

  useEffect(() => {
    const goOffline = () => {
      setOffline(true);
      document.documentElement.setAttribute("data-offline", "true");
      toast("You're offline — changes aren't saved.", "error");
    };
    const goOnline = () => {
      setOffline(false);
      document.documentElement.removeAttribute("data-offline");
    };
    if (typeof navigator !== "undefined" && !navigator.onLine) goOffline();
    window.addEventListener("offline", goOffline);
    window.addEventListener("online", goOnline);
    return () => {
      window.removeEventListener("offline", goOffline);
      window.removeEventListener("online", goOnline);
    };
  }, [toast]);

  if (!offline) return null;
  return (
    <div
      role="status"
      className="fixed inset-x-0 top-0 z-[70] flex items-center justify-center gap-2 bg-warn px-4 py-1.5 text-caption text-white"
    >
      <WifiOff className="h-3.5 w-3.5" aria-hidden />
      You&apos;re offline — changes aren&apos;t saved.
    </div>
  );
}

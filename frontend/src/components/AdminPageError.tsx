import { useEffect } from "react";
import { useRouteError } from "react-router-dom";
import { Button } from "@/components/ui/button";

export default function AdminPageError() {
  const error = useRouteError();
  const downloadFailed =
    error instanceof Error &&
    /dynamically imported module|importing a module script failed|loading chunk|preload css/i.test(
      error.message
    );

  useEffect(() => {
    // A rejected lazy import stays rejected for this document's lifetime.
    // A fresh document also gets the current asset names after an update.
    if (!downloadFailed || !navigator.onLine) return;
    try {
      const key = "bartendro:reload:" + location.pathname;
      const now = Date.now();
      if (now - Number(sessionStorage.getItem(key)) < 60000) return;
      sessionStorage.setItem(key, String(now));
      location.reload();
    } catch {
      // Storage can be disabled. Leave the manual button rather than looping.
    }
  }, [downloadFailed]);

  return (
    <div role="alert" className="mx-auto max-w-md space-y-4 p-6">
      <h1 className="text-xl font-semibold">This page couldn’t open</h1>
      {downloadFailed && <p>Check your connection to Bartendro and reload the page.</p>}
      <Button onClick={() => location.reload()}>Reload page</Button>
    </div>
  );
}

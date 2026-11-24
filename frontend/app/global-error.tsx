"use client";

// Catches errors thrown in the root layout itself. Replaces the whole document,
// so it carries its own <html>/<body> and uses inline styles (tokens may be
// unavailable if the layout failed). 02_AppFlow §2.
export default function GlobalError({
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <html lang="en">
      <body
        style={{
          margin: 0,
          minHeight: "100vh",
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          gap: "16px",
          background: "#0f172a",
          color: "#e8ecf1",
          fontFamily: "ui-sans-serif, system-ui, sans-serif",
          textAlign: "center",
          padding: "16px",
        }}
      >
        <h1 style={{ fontSize: "24px", margin: 0 }}>Something went wrong</h1>
        <p style={{ color: "#94a3b8", maxWidth: "46ch" }}>
          The app hit an unexpected error. Please reload.
        </p>
        <button
          onClick={reset}
          style={{
            height: "40px",
            padding: "0 16px",
            borderRadius: "6px",
            border: "none",
            background: "#4ade80",
            color: "#0f172a",
            fontWeight: 600,
            cursor: "pointer",
          }}
        >
          Try again
        </button>
      </body>
    </html>
  );
}

import type { Config } from "tailwindcss";

/**
 * Tailwind extends FROM the CSS-variable tokens in styles/globals.css
 * (03_UI_Spec.md §2-4). Components use these semantic utilities
 * (bg-surface, text-muted, border-border, ...) — never raw hex.
 */
const config: Config = {
  darkMode: "class",
  content: [
    "./app/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}",
    "./lib/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        // semantic
        bg: "var(--bg)",
        surface: "var(--surface)",
        "surface-2": "var(--surface-2)",
        border: "var(--border)",
        text: "var(--text)",
        "text-muted": "var(--text-muted)",
        accent: "var(--accent)",
        "accent-contrast": "var(--accent-contrast)",
        "accent-tint": "var(--accent-tint)",
        ring: "var(--ring)",
        // status
        info: "var(--info)",
        warn: "var(--warn)",
        danger: "var(--danger)",
        success: "var(--success)",
        "danger-tint": "var(--danger-tint)",
        "warn-tint": "var(--warn-tint)",
        "success-tint": "var(--success-tint)",
        "info-tint": "var(--info-tint)",
        // brand primitives (charts/legends may name them — §6)
        "brand-600": "var(--brand-600)",
        "brand-500": "var(--brand-500)",
        "brand-400": "var(--brand-400)",
        "brand-orange": "var(--brand-orange)",
        "ink-400": "var(--ink-400)",
      },
      fontFamily: {
        sans: ["var(--font-inter)", "ui-sans-serif", "system-ui", "sans-serif"],
        heading: [
          "var(--font-space-grotesk)",
          "ui-sans-serif",
          "system-ui",
          "sans-serif",
        ],
        mono: ["var(--font-jetbrains-mono)", "ui-monospace", "monospace"],
      },
      fontSize: {
        // 03_UI_Spec §3 type scale: [size, { lineHeight, fontWeight }]
        display: ["3rem", { lineHeight: "1.05", fontWeight: "700" }],
        h1: ["2rem", { lineHeight: "1.1", fontWeight: "700" }],
        h2: ["1.5rem", { lineHeight: "1.2", fontWeight: "600" }],
        h3: ["1.25rem", { lineHeight: "1.3", fontWeight: "600" }],
        body: ["1rem", { lineHeight: "1.5", fontWeight: "400" }],
        small: ["0.875rem", { lineHeight: "1.45", fontWeight: "400" }],
        caption: [
          "0.75rem",
          { lineHeight: "1.4", fontWeight: "500", letterSpacing: "0.04em" },
        ],
      },
      borderRadius: {
        sm: "var(--radius-sm)",
        md: "var(--radius-md)",
        lg: "var(--radius-lg)",
      },
      boxShadow: {
        e1: "var(--e1)",
        e2: "var(--e2)",
      },
      maxWidth: {
        content: "1200px",
      },
    },
  },
  plugins: [],
};

export default config;

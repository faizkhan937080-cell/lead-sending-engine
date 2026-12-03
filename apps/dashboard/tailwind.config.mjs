/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "rgb(var(--c-ink) / <alpha-value>)", mute: "rgb(var(--c-mute) / <alpha-value>)", paper: "rgb(var(--c-paper) / <alpha-value>)",
        line: "rgb(var(--c-line) / <alpha-value>)", blue: "rgb(var(--c-blue) / <alpha-value>)", indigo: "rgb(var(--c-indigo) / <alpha-value>)",
        card: "rgb(var(--c-card) / <alpha-value>)", sub: "rgb(var(--c-sub) / <alpha-value>)", sub2: "rgb(var(--c-sub2) / <alpha-value>)",
        ok: "#10B981", red: "#E11D48", alert: "#E11D48",
      },
      fontFamily: {
        sans: ["var(--font-body)", "Inter", "system-ui", "sans-serif"],
        display: ["var(--font-display)", "Plus Jakarta Sans", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "JetBrains Mono", "ui-monospace", "monospace"],
      },
      boxShadow: { glass: "0 1px 2px rgb(0 0 0 / .06)", pop: "0 10px 30px rgb(0 0 0 / .18)" },
      borderRadius: { card: "12px" },
    },
  },
  plugins: [],
};

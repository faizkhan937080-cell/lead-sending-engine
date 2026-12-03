/** @type {import('tailwindcss').Config} */
export default {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: { ink: "#0F172A", mute: "#475569", paper: "#F8FAFC", line: "#E2E8F0", blue: "#2563EB", indigo: "#1D4ED8", red: "#E11D48", alert: "#E11D48" },
      fontFamily: {
        sans: ["var(--font-body)", "Inter", "system-ui", "sans-serif"],
        display: ["var(--font-display)", "Plus Jakarta Sans", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "JetBrains Mono", "ui-monospace", "monospace"],
      },
      boxShadow: { glass: "0 1px 2px rgba(15,23,42,.05)", pop: "0 10px 30px rgba(15,23,42,.12)" },
      borderRadius: { card: "12px" },
    },
  },
  plugins: [],
};

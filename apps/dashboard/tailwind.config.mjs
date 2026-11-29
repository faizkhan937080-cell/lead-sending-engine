/** @type {import('tailwindcss').Config} */
export default {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: { ink: "#1D1D1F", mute: "#6E6E73", paper: "#F5F5F7", blue: "#0071E3", red: "#E11D48", alert: "#FF3131" },
      fontFamily: { sans: ['-apple-system', '"SF Pro Text"', '"Inter"', '"Segoe UI"', "system-ui", "sans-serif"] },
      boxShadow: { glass: "0 1px 0 rgba(255,255,255,.9) inset, 0 8px 28px rgba(29,29,31,.07)" },
      borderRadius: { card: "12px" },
    },
  },
  plugins: [],
};

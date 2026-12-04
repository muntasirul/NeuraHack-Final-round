/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"],
        bengali: [
          "Noto Sans Bengali",
          "Hind Siliguri",
          "Inter",
          "system-ui",
          "sans-serif",
        ],
      },
      colors: {
        canvas: "#0B1120",
        surface: "#111827",
        borderSubtle: "#1E293B",
      },
    },
  },
  plugins: [],
};

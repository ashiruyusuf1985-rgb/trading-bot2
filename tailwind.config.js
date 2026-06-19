/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        graphite: {
          950: "#0B0E11",
          900: "#12161B",
          800: "#181D24",
          700: "#222831",
          600: "#2C333D",
          500: "#3A434F",
        },
        amber: {
          400: "#F0B429",
          500: "#E8A33D",
          600: "#C8841F",
        },
        mint: {
          400: "#3ECF8E",
          500: "#2BB37B",
        },
        crimson: {
          400: "#F2495C",
          500: "#E5484D",
        },
      },
      fontFamily: {
        mono: ["IBM Plex Mono", "ui-monospace", "SFMono-Regular", "monospace"],
        grotesk: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"],
      },
      letterSpacing: {
        widest2: "0.18em",
      },
      boxShadow: {
        led: "0 0 8px 1px var(--tw-shadow-color)",
      },
    },
  },
  plugins: [],
};

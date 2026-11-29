/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        emerald: { 600: "#059669" },
        navy: "#1E3A8A"
      },
      fontFamily: { cairo: ["Cairo", "sans-serif"] }
    }
  },
  plugins: []
};

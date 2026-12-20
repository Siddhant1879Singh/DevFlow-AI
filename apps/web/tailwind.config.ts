import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "#090d16",
        surface: "#0f172a",
        panel: "#131c31",
        border: "#22304a",
        accent: "#3b82f6",
      },
    },
  },
  plugins: [],
};

export default config;

import type { Config } from "tailwindcss";
export default { content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"], theme: { extend: { colors: { paper:"#f5efe6",ink:"#2a1f1a",rose:"#c9477a",gold:"#c89b5a",plum:"#5b2a4a" } } }, plugins: [] } satisfies Config;

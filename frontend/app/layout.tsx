import "./globals.css";
import type { Metadata } from "next";

export const metadata: Metadata = { title: "Glow · Beauty Try-On", description: "Preview your next beauty look" };

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body>{children}</body></html>;
}

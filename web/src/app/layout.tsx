import "./globals.css";
import type { Metadata, Viewport } from "next";
export const metadata: Metadata = { title: "CONSISTENCY Wi-Fi", description: "Reliable Internet. Seamless Connection." };
export const viewport: Viewport = { width: "device-width", initialScale: 1, themeColor: "#071a3d" };
export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (<html lang="en"><body className="min-h-screen bg-slate-100 text-slate-900 antialiased">{children}</body></html>);
}

import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "KROVEX • Enterprise Discord Security & All-in-One Platform",
  description:
    "Anti-nuke, anti-raid, zero-day phishing protection, encrypted Vault disaster recovery, and all-in-one Discord server control.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-[#09090B] text-zinc-100 antialiased">
        {children}
      </body>
    </html>
  );
}

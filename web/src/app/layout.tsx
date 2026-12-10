import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import Script from "next/script";
import { MotionProvider } from "@/components/MotionProvider";
import "./globals.css";

const sans = Inter({
  subsets: ["latin"],
  variable: "--font-sans",
  display: "swap",
});

const mono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "KROVEX Security — Discord Server Protection",
  description:
    "Audit-log Anti-Nuke, composite Anti-Raid, and encrypted Vault recovery with an Owner-Only Discord dashboard.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${sans.variable} ${mono.variable}`}>
      <body className="min-h-screen bg-[#F5F7FB] text-[#172033] font-sans antialiased selection:bg-[#6D5CE7]/20 selection:text-[#172033]">
        <MotionProvider>{children}</MotionProvider>
        <Script src="/toggle.js" strategy="afterInteractive" />
      </body>
    </html>
  );
}

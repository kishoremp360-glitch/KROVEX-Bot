import type { Metadata } from "next";
import { Plus_Jakarta_Sans, JetBrains_Mono } from "next/font/google";
import Script from "next/script";
import { MotionProvider } from "@/components/MotionProvider";
import { LiquidGlassLight } from "@/components/LiquidGlassLight";
import "./globals.css";

const sans = Plus_Jakarta_Sans({
  subsets: ["latin"],
  variable: "--font-sans",
  display: "swap",
});

const mono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
  display: "swap",
});

const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL || "https://krovex-web.onrender.com";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: {
    default: "KROVEX Security — Discord Server Protection",
    template: "%s | KROVEX Security",
  },
  description:
    "Audit-log anti-nuke, composite anti-raid, anti-phishing, moderation, and an owner-only Discord dashboard for KROVEX.",
  applicationName: "KROVEX Security",
  keywords: ["Discord bot", "anti-nuke", "anti-raid", "anti-phishing", "Discord security", "moderation", "KROVEX"],
  openGraph: {
    type: "website",
    url: SITE_URL,
    siteName: "KROVEX Security",
    title: "KROVEX Security — Discord Server Protection",
    description: "Protect your Discord server with audit-log anti-nuke, anti-raid scoring, anti-phishing, and owner-only controls.",
    images: [{ url: "/opengraph-image", width: 1200, height: 630, alt: "KROVEX Security" }],
  },
  twitter: {
    card: "summary_large_image",
    title: "KROVEX Security — Discord Server Protection",
    description: "Audit-log anti-nuke, anti-raid, anti-phishing, and owner-only Discord dashboard.",
    images: ["/opengraph-image"],
  },
  robots: { index: true, follow: true },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${sans.variable} ${mono.variable}`}>
      <body className="min-h-screen bg-[#F5F7FB] text-[#172033] font-sans antialiased selection:bg-[#6D5CE7]/20 selection:text-[#172033]">
        <LiquidGlassLight />
        <MotionProvider>{children}</MotionProvider>
        <Script src="/toggle.js" strategy="afterInteractive" />
      </body>
    </html>
  );
}

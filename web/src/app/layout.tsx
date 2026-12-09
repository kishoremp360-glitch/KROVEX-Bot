import type { Metadata } from "next";
import { Plus_Jakarta_Sans, JetBrains_Mono, Orbitron } from "next/font/google";
import { MotionProvider } from "@/components/MotionProvider";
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

const display = Orbitron({
  subsets: ["latin"],
  variable: "--font-display",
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
    <html lang="en" className={`dark ${sans.variable} ${mono.variable} ${display.variable}`}>
      <body className="min-h-screen bg-[#080A12] text-[#F8FAFC] font-sans antialiased selection:bg-[#8B5CF6]/30 selection:text-white">
        <MotionProvider>{children}</MotionProvider>
      </body>
    </html>
  );
}

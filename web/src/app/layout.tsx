import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "KROVEX SECURITY • Enterprise Discord Protection Platform",
  description:
    "Prevention, Detection, Safe Containment, Encrypted Recovery, and Live Verification for Discord communities.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-[#080A12] text-[#F8FAFC] antialiased">
        {children}
      </body>
    </html>
  );
}

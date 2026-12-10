import { ImageResponse } from "next/og";

export const size = { width: 1200, height: 630 };
export const contentType = "image/png";

export default function OpenGraphImage() {
  return new ImageResponse(
    (
      <div
        style={{
          height: "100%",
          width: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          background: "linear-gradient(135deg, #0f1320 0%, #171d2e 45%, #2a2457 100%)",
          color: "#F8FAFC",
          padding: "56px 64px",
          fontFamily: "sans-serif",
          position: "relative",
        }}
      >
        <div style={{ position: "absolute", inset: 0, backgroundImage: "radial-gradient(circle at 20% 20%, rgba(109,92,231,0.35), transparent 35%), radial-gradient(circle at 80% 30%, rgba(79,139,255,0.25), transparent 30%)" }} />
        <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
          <div style={{ width: 56, height: 56, borderRadius: 16, background: "linear-gradient(135deg,#6D5CE7,#4F8BFF)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 28, fontWeight: 800 }}>K</div>
          <div style={{ display: "flex", flexDirection: "column" }}>
            <div style={{ fontSize: 28, fontWeight: 800, letterSpacing: 1 }}>KROVEX SECURITY</div>
            <div style={{ fontSize: 16, color: "#C7D2FE" }}>Discord server protection & owner control</div>
          </div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 18, maxWidth: 900 }}>
          <div style={{ display: "flex", flexDirection: "column", fontSize: 62, fontWeight: 800, lineHeight: 1.05 }}>
            <span>See the signal.</span>
            <span>Choose the response.</span>
          </div>
          <div style={{ display: "flex", fontSize: 26, color: "#CBD5E1", lineHeight: 1.35 }}>Anti-nuke • Anti-raid • Anti-phishing • Moderation • Owner-only dashboard</div>
        </div>
        <div style={{ display: "flex", gap: 14, fontSize: 18, color: "#E2E8F0" }}>
          <div style={{ padding: "10px 16px", borderRadius: 999, background: "rgba(255,255,255,0.08)", border: "1px solid rgba(255,255,255,0.12)" }}>krovex-web.onrender.com</div>
          <div style={{ padding: "10px 16px", borderRadius: 999, background: "rgba(109,92,231,0.22)", border: "1px solid rgba(109,92,231,0.35)" }}>Owner-verified controls</div>
        </div>
      </div>
    ),
    size
  );
}

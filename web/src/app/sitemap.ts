import type { MetadataRoute } from "next";

export default function sitemap(): MetadataRoute.Sitemap {
  const site = process.env.NEXT_PUBLIC_SITE_URL || "https://krovex-web.onrender.com";
  const now = new Date();
  const routes = ["/", "/features", "/commands", "/docs", "/support", "/owner", "/dashboard"];
  return routes.map((route, i) => ({
    url: `${site}${route}`,
    lastModified: now,
    changeFrequency: route === "/" ? "weekly" : "monthly",
    priority: route === "/" ? 1 : route === "/dashboard" ? 0.7 : 0.8 - i * 0.03,
  }));
}

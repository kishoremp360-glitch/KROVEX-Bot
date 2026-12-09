import { notFound } from "next/navigation";
import { PublicNavbar } from "@/components/PublicNavbar";
import { FeatureDetailClient } from "@/components/FeatureDetailClient";
import { FEATURES_DATA, getFeatureBySlug } from "@/lib/featuresData";

export function generateStaticParams() {
  return FEATURES_DATA.map((f) => ({ slug: f.slug }));
}

export default async function FeatureDetailPage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  const feature = getFeatureBySlug(slug);
  if (!feature) notFound();

  return (
    <div className="min-h-screen flex flex-col bg-[#F5F7FB] text-[#172033] cyber-grid">
      <PublicNavbar />
      <main className="flex-1">
        <FeatureDetailClient feature={feature} />
      </main>
    </div>
  );
}

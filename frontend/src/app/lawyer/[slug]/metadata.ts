import { Metadata } from "next";

export async function generateMetadata({ params }: { params: { slug: string } }): Promise<Metadata> {
  // Fetch profile data for metadata
  const apiUrl = process.env.NEXT_PUBLIC_API_URL || "http://localhost:1001";
  
  try {
    const response = await fetch(`${apiUrl}/api/public/lawyer/${params.slug}`, {
      next: { revalidate: 3600 } // Revalidate every hour
    });

    if (!response.ok) {
      return {
        title: "Lawyer Profile | LegalIndia.ai",
        description: "Lawyer profile on LegalIndia.ai",
      };
    }

    const profile = await response.json();
    
    const title = `${profile.full_name} - ${profile.practice_areas?.join(", ") || "Lawyer"} in ${profile.address?.city || ""} | LegalIndia.ai`;
    const description = profile.bio 
      ? `${profile.bio.substring(0, 160)}...`
      : `${profile.full_name} - ${profile.designation}${profile.law_firm ? ` at ${profile.law_firm}` : ""} in ${profile.address?.city || ""}. Contact for ${profile.practice_areas?.join(", ") || "legal services"}.`;

    return {
      title,
      description,
      openGraph: {
        title,
        description,
        images: profile.photo_url ? [profile.photo_url] : [],
        type: "profile",
        url: `https://legalindia.ai/lawyer/${params.slug}`,
      },
      twitter: {
        card: "summary",
        title,
        description,
        images: profile.photo_url ? [profile.photo_url] : [],
      },
    };
  } catch (error) {
    return {
      title: "Lawyer Profile | LegalIndia.ai",
      description: "Lawyer profile on LegalIndia.ai",
    };
  }
}


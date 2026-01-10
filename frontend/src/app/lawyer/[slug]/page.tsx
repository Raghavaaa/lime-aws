"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Image from "next/image";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import Script from "next/script";
import { Phone, Mail, MapPin, Briefcase, Award, Globe, Share2, MessageCircle, Calendar, Building2, CheckCircle2, Scale, Gavel } from "lucide-react";

interface LawyerProfile {
  slug: string;
  full_name: string;
  photo_url?: string;
  designation: string;
  bar_council_number?: string;
  law_firm?: string;
  bio?: string;
  practice_areas: string[];
  expertise: string[];
  courts: string[];
  languages: string[];
  years_of_experience?: number;
  address: {
    street?: string;
    city?: string;
    state?: string;
    pincode?: string;
  };
  phone?: string;
  email?: string;
  verified: boolean;
  views: number;
}

export default function LawyerProfilePage() {
  const params = useParams();
  const slug = params.slug as string;
  const [profile, setProfile] = useState<LawyerProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showShareModal, setShowShareModal] = useState(false);

  useEffect(() => {
    const fetchProfile = async () => {
      if (!slug) {
        setLoading(false);
        setError("Invalid profile slug");
        return;
      }

      try {
        // Get API URL
        const apiUrl = typeof window !== "undefined"
          ? (process.env.NEXT_PUBLIC_API_URL || 
             (window.location.hostname === "localhost" 
               ? "http://localhost:1001" 
               : "https://api.legalindia.ai"))
          : "http://localhost:1001";
        
        const url = `${apiUrl}/api/public/lawyer/${slug}`;
        console.log("Fetching profile from:", url);
        
        // Create AbortController for timeout
        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), 10000); // 10 second timeout
        
        try {
          const response = await fetch(url, {
            signal: controller.signal,
            headers: {
              'Accept': 'application/json',
            },
          });
          
          clearTimeout(timeoutId);

          if (!response.ok) {
            const errorText = await response.text().catch(() => "");
            console.error("API error:", response.status, errorText);
            if (response.status === 404) {
              setError("Profile not found or not publicly available");
            } else {
              setError(`Failed to load profile (${response.status})`);
            }
            setLoading(false);
            return;
          }

          const data = await response.json();
          console.log("Profile data received:", data);
          setProfile(data);
        } catch (fetchErr: any) {
          clearTimeout(timeoutId);
          if (fetchErr.name === 'AbortError') {
            throw new Error('Request timeout - server took too long to respond');
          }
          throw fetchErr;
        }
      } catch (err) {
        console.error("Error fetching profile:", err);
        setError(`Failed to load profile: ${err instanceof Error ? err.message : 'Network error'}`);
      } finally {
        setLoading(false);
      }
    };

    fetchProfile();
  }, [slug]);

  // Helper to get API URL
  const getApiUrl = () => {
    if (typeof window === "undefined") return "http://localhost:1001";
    const apiUrl = process.env.NEXT_PUBLIC_API_URL || 
      (window.location.hostname === "localhost" 
        ? "http://localhost:1001" 
        : "https://api.legalindia.ai");
    return apiUrl;
  };

  const handleShare = async (method: "link" | "whatsapp" | "email") => {
    const url = window.location.href;
    const message = `Check out ${profile?.full_name}'s profile: ${url}`;

    if (method === "link") {
      await navigator.clipboard.writeText(url);
      alert("Link copied to clipboard!");
    } else if (method === "whatsapp") {
      window.open(
        `https://wa.me/?text=${encodeURIComponent(message)}`,
        "_blank"
      );
    } else if (method === "email") {
      window.location.href = `mailto:?subject=${encodeURIComponent(
        `${profile?.full_name}'s Profile`
      )}&body=${encodeURIComponent(message)}`;
    }
  };

  const getGoogleMapsLink = (): string | undefined => {
    if (!profile?.address) return undefined;
    const { street, city, state, pincode } = profile.address;
    const address = [street, city, state, pincode].filter(Boolean).join(", ");
    if (!address) return undefined;
    return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(address)}`;
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-gray-50 to-gray-100">
        <div className="text-center">
          <div className="inline-block animate-spin rounded-full h-12 w-12 border-4 border-primary border-t-transparent"></div>
          <p className="mt-4 text-muted-foreground text-lg">Loading profile...</p>
        </div>
      </div>
    );
  }

  if (error || !profile) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gradient-to-br from-gray-50 to-gray-100">
        <div className="text-center max-w-md px-4">
          <div className="text-6xl mb-4">🔍</div>
          <h1 className="text-3xl font-bold mb-4">Profile Not Found</h1>
          <p className="text-muted-foreground mb-8 text-lg">{error || "This profile is not available"}</p>
          <Link href="/">
            <Button size="lg">Go to Home</Button>
          </Link>
        </div>
      </div>
    );
  }

  const fullAddress = [
    profile.address.street,
    profile.address.city,
    profile.address.state,
    profile.address.pincode,
  ]
    .filter(Boolean)
    .join(", ");

  // Get initials for avatar
  const getInitials = (name: string) => {
    const parts = name.split(" ");
    if (parts.length >= 2) {
      return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
    }
    return name.substring(0, 2).toUpperCase();
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-blue-50/30 via-purple-50/20 to-pink-50/30">
      {/* Header */}
      <header className="bg-white/80 backdrop-blur-md border-b border-blue-100/50 shadow-sm sticky top-0 z-40">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-4">
          <div className="flex items-center justify-between">
            <Link href="/" className="text-2xl font-bold bg-gradient-to-r from-blue-600 to-purple-600 bg-clip-text text-transparent hover:opacity-80 transition-opacity">
              LegalIndia.ai
            </Link>
            <Button variant="ghost" size="sm" onClick={() => setShowShareModal(true)} className="hover:bg-blue-50">
              <Share2 className="w-4 h-4 mr-2" />
              Share
            </Button>
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <div className="bg-gradient-to-r from-blue-100/40 via-purple-100/30 to-pink-100/40 border-b border-blue-200/30">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-12">
          <div className="flex flex-col md:flex-row items-center md:items-start gap-8">
            {/* Photo */}
            <div className="relative flex-shrink-0">
              {profile.photo_url && profile.photo_url !== '/uploads/profiles/test/test.jpg' ? (
                <div className="relative">
                  <img
                    src={`${getApiUrl()}${profile.photo_url}`}
                    alt={profile.full_name}
                    width={240}
                    height={240}
                    className="rounded-3xl object-cover border-4 border-white shadow-2xl w-[240px] h-[240px] ring-4 ring-blue-200/50"
                    loading="eager"
                    onError={(e) => {
                      // Fallback to placeholder if image fails to load
                      console.error("Image failed to load:", `${getApiUrl()}${profile.photo_url}`);
                      const target = e.currentTarget;
                      target.style.display = 'none';
                      const placeholder = target.nextElementSibling as HTMLElement;
                      if (placeholder) {
                        placeholder.classList.remove('hidden');
                      }
                    }}
                  />
                  <div className="hidden w-[240px] h-[240px] rounded-3xl bg-gradient-to-br from-blue-200/40 via-purple-200/30 to-pink-200/40 flex items-center justify-center text-6xl font-bold text-blue-700 border-4 border-white shadow-2xl ring-4 ring-blue-200/50">
                    {getInitials(profile.full_name)}
                  </div>
                  {profile.verified && (
                    <div className="absolute -top-2 -right-2 bg-gradient-to-br from-green-400 to-green-600 text-white rounded-full p-2.5 shadow-xl ring-4 ring-white z-10">
                      <CheckCircle2 className="w-6 h-6" />
                    </div>
                  )}
                </div>
              ) : (
                <div className="relative">
                  <div className="w-[240px] h-[240px] rounded-3xl bg-gradient-to-br from-blue-200/40 via-purple-200/30 to-pink-200/40 flex items-center justify-center text-6xl font-bold text-blue-700 border-4 border-white shadow-2xl ring-4 ring-blue-200/50">
                    {getInitials(profile.full_name)}
                  </div>
                  {profile.verified && (
                    <div className="absolute -top-2 -right-2 bg-gradient-to-br from-green-400 to-green-600 text-white rounded-full p-2.5 shadow-xl ring-4 ring-white z-10">
                      <CheckCircle2 className="w-6 h-6" />
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Info */}
            <div className="flex-1 text-center md:text-left">
              <div className="mb-4">
                <div className="flex items-center justify-center md:justify-start gap-3 mb-3">
                  <h1 className="text-4xl md:text-5xl font-bold text-gray-900">
                    {profile.full_name}
                  </h1>
                  {profile.verified && (
                    <div className="inline-flex items-center gap-1.5 px-3 py-1 bg-gradient-to-r from-green-50 to-emerald-50 border border-green-200 rounded-full">
                      <CheckCircle2 className="w-5 h-5 text-green-600" />
                      <span className="text-sm font-semibold text-green-700">Verified</span>
                    </div>
                  )}
                </div>
                <div className="flex flex-wrap items-center justify-center md:justify-start gap-3 mb-4">
                  <span className="inline-flex items-center gap-2 px-4 py-2 bg-white/80 backdrop-blur-sm rounded-full shadow-md text-lg font-medium text-gray-700 border border-blue-100">
                    <Briefcase className="w-5 h-5 text-blue-600" />
                    {profile.designation}
                  </span>
                  {profile.law_firm && (
                    <span className="inline-flex items-center gap-2 px-4 py-2 bg-white/80 backdrop-blur-sm rounded-full shadow-md text-lg text-gray-600 border border-purple-100">
                      <Building2 className="w-5 h-5 text-purple-600" />
                      {profile.law_firm}
                    </span>
                  )}
                  {profile.bar_council_number && (
                    <span className="inline-flex items-center gap-2 px-4 py-2 bg-white/80 backdrop-blur-sm rounded-full shadow-md text-sm font-semibold text-gray-700 border border-amber-100">
                      <Scale className="w-4 h-4 text-amber-600" />
                      Bar: {profile.bar_council_number}
                    </span>
                  )}
                </div>
              </div>

              {/* Contact Info */}
              <div className="flex flex-wrap gap-3 justify-center md:justify-start mb-6">
                {profile.phone && (
                  <a
                    href={`tel:${profile.phone}`}
                    className="inline-flex items-center gap-2 px-4 py-2 bg-white/90 backdrop-blur-sm rounded-xl shadow-md hover:shadow-lg transition-all text-gray-700 hover:text-blue-600 border border-blue-100"
                  >
                    <Phone className="w-5 h-5 text-blue-500" />
                    <span className="font-medium">{profile.phone}</span>
                  </a>
                )}
                {profile.email && (
                  <a
                    href={`mailto:${profile.email}`}
                    className="inline-flex items-center gap-2 px-4 py-2 bg-white/90 backdrop-blur-sm rounded-xl shadow-md hover:shadow-lg transition-all text-gray-700 hover:text-purple-600 border border-purple-100"
                  >
                    <Mail className="w-5 h-5 text-purple-500" />
                    <span className="font-medium">{profile.email}</span>
                  </a>
                )}
              </div>

              {/* Action Buttons */}
              <div className="flex flex-wrap gap-3 justify-center md:justify-start">
                {profile.phone && (
                  <a 
                    href={`https://wa.me/${profile.phone.replace(/\D/g, "")}`} 
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <Button size="lg" className="gap-2 bg-gradient-to-r from-green-500 to-green-600 hover:from-green-600 hover:to-green-700 shadow-lg">
                      <MessageCircle className="w-5 h-5" />
                      Contact via WhatsApp
                    </Button>
                  </a>
                )}
                <Button size="lg" variant="outline" onClick={() => setShowShareModal(true)} className="gap-2 border-2 shadow-md hover:shadow-lg">
                  <Share2 className="w-5 h-5" />
                  Share Profile
                </Button>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Main Content */}
      <main className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-12">
        <div className="grid lg:grid-cols-3 gap-8">
          {/* Left Column - Main Content */}
          <div className="lg:col-span-2 space-y-6">
            {/* About Section */}
            {profile.bio && (
              <Card className="p-8 shadow-lg border-0 bg-white/80 backdrop-blur-sm">
                <h2 className="text-2xl font-bold mb-4 flex items-center gap-2 text-gray-800">
                  <Award className="w-6 h-6 text-blue-600" />
                  About
                </h2>
                <p className="text-gray-700 leading-relaxed whitespace-pre-line text-lg">
                  {profile.bio}
                </p>
              </Card>
            )}

            {/* Practice Areas */}
            {profile.practice_areas.length > 0 && (
              <Card className="p-8 shadow-lg border-0 bg-gradient-to-br from-blue-50/50 to-purple-50/50">
                <h2 className="text-2xl font-bold mb-6 flex items-center gap-2 text-gray-800">
                  <Briefcase className="w-6 h-6 text-blue-600" />
                  Practice Areas
                </h2>
                <div className="flex flex-wrap gap-3">
                  {profile.practice_areas.map((area, idx) => (
                    <span
                      key={idx}
                      className="px-4 py-2 bg-white/90 backdrop-blur-sm text-blue-700 rounded-xl font-medium text-sm shadow-md hover:shadow-lg hover:bg-white transition-all border border-blue-100"
                    >
                      {area}
                    </span>
                  ))}
                </div>
              </Card>
            )}

            {/* Expertise */}
            {profile.expertise?.length > 0 && (
              <Card className="p-8 shadow-lg border-0 bg-gradient-to-br from-purple-50/50 to-pink-50/50">
                <h2 className="text-2xl font-bold mb-6 flex items-center gap-2 text-gray-800">
                  <Award className="w-6 h-6 text-purple-600" />
                  Areas of Expertise
                </h2>
                <div className="flex flex-wrap gap-3">
                  {profile.expertise.map((exp, idx) => (
                    <span
                      key={idx}
                      className="px-4 py-2 bg-white/90 backdrop-blur-sm text-purple-700 rounded-xl font-medium text-sm shadow-md hover:shadow-lg hover:bg-white transition-all border border-purple-100"
                    >
                      {exp}
                    </span>
                  ))}
                </div>
              </Card>
            )}

            {/* Courts */}
            {profile.courts?.length > 0 && (
              <Card className="p-8 shadow-lg border-0 bg-gradient-to-br from-amber-50/50 to-orange-50/50">
                <h2 className="text-2xl font-bold mb-6 flex items-center gap-2 text-gray-800">
                  <Gavel className="w-6 h-6 text-amber-600" />
                  Courts Available
                </h2>
                <div className="flex flex-wrap gap-3">
                  {profile.courts.map((court, idx) => (
                    <span
                      key={idx}
                      className="px-4 py-2 bg-white/90 backdrop-blur-sm text-amber-700 rounded-xl font-medium text-sm shadow-md hover:shadow-lg hover:bg-white transition-all border border-amber-100"
                    >
                      {court}
                    </span>
                  ))}
                </div>
              </Card>
            )}

            {/* Location */}
            {fullAddress && (
              <Card className="p-8 shadow-lg border-0 bg-white/80 backdrop-blur-sm">
                <h2 className="text-2xl font-bold mb-4 flex items-center gap-2 text-gray-800">
                  <MapPin className="w-6 h-6 text-blue-600" />
                  Location
                </h2>
                <p className="text-gray-700 mb-6 text-lg">{fullAddress}</p>
                {getGoogleMapsLink() && (
                  <a 
                    href={getGoogleMapsLink()!} 
                    target="_blank" 
                    rel="noopener noreferrer"
                  >
                    <Button variant="outline" className="gap-2 border-2 shadow-md hover:shadow-lg hover:bg-blue-50">
                      <MapPin className="w-4 h-4" />
                      Get Directions on Google Maps
                    </Button>
                  </a>
                )}
              </Card>
            )}
          </div>

          {/* Right Column - Sidebar */}
          <div className="space-y-6">
            {/* Quick Info Card */}
            <Card className="p-6 shadow-lg border-0 bg-white/80 backdrop-blur-sm">
              <h3 className="text-lg font-bold mb-4 text-gray-900">Quick Info</h3>
              <div className="space-y-4">
                {profile.years_of_experience && (
                  <div className="flex items-center gap-3 p-3 rounded-xl bg-blue-50/50 border border-blue-100">
                    <div className="p-2 bg-blue-100 rounded-lg">
                      <Calendar className="w-5 h-5 text-blue-600" />
                    </div>
                    <div>
                      <p className="text-xs text-gray-500 uppercase tracking-wide">Experience</p>
                      <p className="font-bold text-gray-900 text-lg">
                        {profile.years_of_experience} {profile.years_of_experience === 1 ? 'year' : 'years'}
                      </p>
                    </div>
                  </div>
                )}

                {profile.languages.length > 0 && (
                  <div className="flex items-start gap-3 p-3 rounded-xl bg-purple-50/50 border border-purple-100">
                    <div className="p-2 bg-purple-100 rounded-lg">
                      <Globe className="w-5 h-5 text-purple-600" />
                    </div>
                    <div>
                      <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Languages</p>
                      <p className="font-semibold text-gray-900">
                        {profile.languages.join(", ")}
                      </p>
                    </div>
                  </div>
                )}

                {profile.bar_council_number && (
                  <div className="flex items-center gap-3 p-3 rounded-xl bg-amber-50/50 border border-amber-100">
                    <div className="p-2 bg-amber-100 rounded-lg">
                      <Scale className="w-5 h-5 text-amber-600" />
                    </div>
                    <div>
                      <p className="text-xs text-gray-500 uppercase tracking-wide">Bar Council</p>
                      <p className="font-bold text-gray-900 text-lg">
                        {profile.bar_council_number}
                      </p>
                    </div>
                  </div>
                )}
              </div>
            </Card>

            {/* Stats Card */}
            <Card className="p-6 shadow-lg border-0 bg-gradient-to-br from-blue-100/60 via-purple-100/40 to-pink-100/60">
              <div className="text-center">
                <div className="text-3xl font-bold text-blue-700 mb-2">
                  {profile.views.toLocaleString()}
                </div>
                <p className="text-sm text-gray-600 font-medium">Profile Views</p>
              </div>
            </Card>
          </div>
        </div>
      </main>

      {/* Footer */}
      <footer className="bg-white/80 backdrop-blur-sm border-t border-blue-100/50 mt-16">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
          <div className="text-center text-gray-600">
            <p className="text-lg">Powered by <span className="font-bold bg-gradient-to-r from-blue-600 to-purple-600 bg-clip-text text-transparent">LegalIndia.ai</span></p>
            <p className="text-sm mt-2">AI-powered legal research and assistance</p>
          </div>
        </div>
      </footer>

      {/* Structured Data (JSON-LD) for SEO */}
      {profile && (
        <Script
          id="structured-data"
          type="application/ld+json"
          dangerouslySetInnerHTML={{
            __html: JSON.stringify({
              "@context": "https://schema.org",
              "@type": "LegalService",
              "name": profile.full_name,
              "description": profile.bio || `${profile.full_name} - ${profile.designation}`,
              "provider": {
                "@type": "Person",
                "name": profile.full_name,
                "jobTitle": profile.designation,
                ...(profile.photo_url && { image: profile.photo_url }),
              },
              ...(fullAddress && {
                "address": {
                  "@type": "PostalAddress",
                  "streetAddress": profile.address.street || "",
                  "addressLocality": profile.address.city || "",
                  "addressRegion": profile.address.state || "",
                  "postalCode": profile.address.pincode || "",
                },
              }),
              ...(profile.practice_areas && profile.practice_areas.length > 0 && {
                "serviceType": profile.practice_areas,
              }),
              ...(profile.address.city && {
                "areaServed": {
                  "@type": "City",
                  "name": profile.address.city,
                },
              }),
            }),
          }}
        />
      )}

      {/* Share Modal */}
      {showShareModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4" onClick={() => setShowShareModal(false)}>
          <Card className="p-6 max-w-md w-full" onClick={(e) => e.stopPropagation()}>
            <h2 className="text-2xl font-bold mb-6">Share Profile</h2>
            <div className="space-y-3">
              <Button
                className="w-full justify-start gap-3"
                onClick={() => handleShare("link")}
              >
                <Share2 className="w-5 h-5" />
                Copy Link
              </Button>
              <Button
                className="w-full justify-start gap-3"
                variant="outline"
                onClick={() => handleShare("whatsapp")}
              >
                <MessageCircle className="w-5 h-5" />
                Share on WhatsApp
              </Button>
              <Button
                className="w-full justify-start gap-3"
                variant="outline"
                onClick={() => handleShare("email")}
              >
                <Mail className="w-5 h-5" />
                Share via Email
              </Button>
              <Button
                className="w-full mt-4"
                variant="ghost"
                onClick={() => setShowShareModal(false)}
              >
                Cancel
              </Button>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}

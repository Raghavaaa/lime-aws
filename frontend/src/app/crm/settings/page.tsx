/**
 * Settings Page - User preferences and settings
 */

"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Input } from "@/components/ui/input";
import { getAuthToken } from "@/lib/auth";
import { ArrowLeft, Sparkles, Save, RefreshCw, Globe, Upload, MapPin } from "lucide-react";
import Link from "next/link";
import { apiBase, getAuthHeadersAsync } from "@/lib/config";

export default function SettingsPage() {
  const router = useRouter();
  const [settings, setSettings] = useState({
    email_notifications: true,
    research_notifications: true,
    case_updates: true,
  });
  
  // Prompt Management State
  const [promptContent, setPromptContent] = useState("");
  const [promptLoading, setPromptLoading] = useState(false);
  const [promptSaving, setPromptSaving] = useState(false);

  // Public Profile State
  const [publicProfile, setPublicProfile] = useState({
    public: false,
    slug: "",
    bio: "",
    practice_areas: [] as string[],
    languages: [] as string[],
    years_of_experience: "",
    designation: "Advocate",
    show_phone: true,
    show_email: false,
    address: {
      street: "",
      city: "",
      state: "",
      pincode: "",
    },
    photo_url: "",
    profile_url: "",
    expertise: "",
    courts: "",
    bar_council_number: "",
    law_firm: "",
    verified: false,
  });
  const [profileLoading, setProfileLoading] = useState(false);
  const [profileSaving, setProfileSaving] = useState(false);
  const [practiceAreaInput, setPracticeAreaInput] = useState("");
  const [languageInput, setLanguageInput] = useState("");
  const [photoUploadStatus, setPhotoUploadStatus] = useState<{
    uploading: boolean;
    success: boolean;
    error: string | null;
    message: string | null;
  }>({
    uploading: false,
    success: false,
    error: null,
    message: null,
  });

  useEffect(() => {
    loadPrompt();
    loadPublicProfile();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  
  async function loadPrompt() {
    setPromptLoading(true);
    try {
      const response = await fetch(`${apiBase}/api/crm/prompt`, {
        headers: await getAuthHeadersAsync(),
      });

      if (response.ok) {
        const data = await response.json();
        setPromptContent(data.content || "");
      }
    } catch (error) {
      console.error("Failed to load prompt:", error);
    } finally {
      setPromptLoading(false);
    }
  }

  async function loadPublicProfile() {
    setProfileLoading(true);
    try {
      const response = await fetch(`${apiBase}/api/crm/profile/public`, {
        headers: await getAuthHeadersAsync(),
      });

      if (response.ok) {
        const data = await response.json();
        setPublicProfile({
          public: data.public || false,
          slug: data.slug || "",
          bio: data.bio || "",
          practice_areas: data.practice_areas || [],
          languages: data.languages || [],
          years_of_experience: data.years_of_experience?.toString() || "",
          designation: data.designation || "Advocate",
          show_phone: data.show_phone !== false,
          show_email: data.show_email || false,
          address: data.address || {
            street: "",
            city: "",
            state: "",
            pincode: "",
          },
          photo_url: data.photo_url || "",
          profile_url: data.profile_url || "",
          expertise: data.expertise || "",
          courts: data.courts || "",
          bar_council_number: data.bar_council_number || "",
          law_firm: data.law_firm || "",
          verified: data.verified || false,
        });
      }
    } catch (error) {
      console.error("Failed to load public profile:", error);
    } finally {
      setProfileLoading(false);
    }
  }

  async function generateSlug() {
    try {
      // Get lawyer's name and city
        const response = await fetch(`${apiBase}/api/crm/me`, {
          headers: await getAuthHeadersAsync(),
        });
      
      if (response.ok) {
        const lawyer = await response.json();
        const city = publicProfile.address.city || "city";
        
        const slugResponse = await fetch(`${apiBase}/api/crm/profile/generate-slug`, {
          method: "POST",
          headers: {
            ...(await getAuthHeadersAsync()),
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            full_name: lawyer.full_name,
            city: city,
          }),
        });
        
        if (slugResponse.ok) {
          const slugData = await slugResponse.json();
          setPublicProfile({ ...publicProfile, slug: slugData.slug });
        }
      }
    } catch (error) {
      console.error("Failed to generate slug:", error);
    }
  }

  async function geocodeAddress() {
    try {
      const address = [
        publicProfile.address.street,
        publicProfile.address.city,
        publicProfile.address.state,
        publicProfile.address.pincode,
      ]
        .filter(Boolean)
        .join(", ");

      if (address) {
        const response = await fetch(
          `https://nominatim.openstreetmap.org/search?format=json&q=${encodeURIComponent(address)}&limit=1`
        );

        if (response.ok) {
          const data = await response.json();
          if (data.length > 0) {
            setPublicProfile({
              ...publicProfile,
              address: {
                ...publicProfile.address,
                // Update with geocoded data if needed
              },
            });
            alert("Address geocoded successfully!");
          }
        }
      }
    } catch (error) {
      console.error("Failed to geocode address:", error);
    }
  }

  async function handlePhotoUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;

    setPhotoUploadStatus({
      uploading: true,
      success: false,
      error: null,
      message: "Preparing upload...",
    });

    if (!file.type.startsWith("image/")) {
      setPhotoUploadStatus({
        uploading: false,
        success: false,
        error: "Please select an image file (JPG or PNG)",
        message: null,
      });
      setTimeout(() => setPhotoUploadStatus(prev => ({ ...prev, error: null })), 5000);
      return;
    }

    if (file.size > 5 * 1024 * 1024) {
      setPhotoUploadStatus({
        uploading: false,
        success: false,
        error: "File size must be less than 5MB",
        message: null,
      });
      setTimeout(() => setPhotoUploadStatus(prev => ({ ...prev, error: null })), 5000);
      return;
    }

    const token = localStorage.getItem("auth_token") || sessionStorage.getItem("auth_token");
    if (!token) {
      setPhotoUploadStatus({
        uploading: false,
        success: false,
        error: "Please login first",
        message: null,
      });
      setTimeout(() => setPhotoUploadStatus(prev => ({ ...prev, error: null })), 5000);
      return;
    }

    const formData = new FormData();
    formData.append("file", file);
    
    const cleanApiBase = apiBase.replace(/\/$/, '');
    const uploadUrl = `${cleanApiBase}/api/crm/profile/photo`;
    
    setPhotoUploadStatus(prev => ({ ...prev, message: "Uploading..." }));

    try {
      const response = await fetch(uploadUrl, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
        },
        body: formData,
      });

      if (response.ok) {
        const data = await response.json();
        const photoUrl = data.photo_url || data.saved_photo_url;
        
        if (photoUrl) {
          setPublicProfile(prev => ({ ...prev, photo_url: photoUrl }));
          await loadPublicProfile();
          
          setPhotoUploadStatus({
            uploading: false,
            success: true,
            error: null,
            message: "Photo uploaded successfully!",
          });
          setTimeout(() => {
            setPhotoUploadStatus(prev => ({ ...prev, success: false, message: null }));
          }, 5000);
        } else {
          throw new Error("No photo URL in response");
        }
      } else {
        const errorData = await response.json().catch(() => ({ detail: response.statusText }));
        setPhotoUploadStatus({
          uploading: false,
          success: false,
          error: errorData.detail || `Upload failed: ${response.status}`,
          message: null,
        });
        setTimeout(() => setPhotoUploadStatus(prev => ({ ...prev, error: null })), 8000);
      }
    } catch (error: any) {
      console.error("Upload error:", error);
      setPhotoUploadStatus({
        uploading: false,
        success: false,
        error: error.message || "Upload failed",
        message: null,
      });
      setTimeout(() => setPhotoUploadStatus(prev => ({ ...prev, error: null })), 8000);
    }
  }

  async function savePublicProfile() {
    setProfileSaving(true);
    try {
      const response = await fetch(`${apiBase}/api/crm/profile/public`, {
        method: "PUT",
        headers: {
          ...(await getAuthHeadersAsync()),
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          public: publicProfile.public,
          slug: publicProfile.slug,
          bio: publicProfile.bio,
          practice_areas: publicProfile.practice_areas,
          languages: publicProfile.languages,
          years_of_experience: publicProfile.years_of_experience ? parseInt(publicProfile.years_of_experience) : undefined,
          designation: publicProfile.designation,
          show_phone: publicProfile.show_phone,
          show_email: publicProfile.show_email,
          address: publicProfile.address,
          expertise: publicProfile.expertise,
          courts: publicProfile.courts,
        }),
      });

      if (response.ok) {
        const data = await response.json();
        setPublicProfile({ ...publicProfile, profile_url: data.profile_url || "" });
        alert("✅ Public profile saved successfully!");
        await loadPublicProfile();
      } else {
        const error = await response.json();
        alert("❌ Failed to save profile: " + (error.detail || "Unknown error"));
      }
    } catch (error) {
      console.error("Failed to save public profile:", error);
      alert("❌ Failed to save profile");
    } finally {
      setProfileSaving(false);
    }
  }

  return (
    <div className="container mx-auto px-4 py-8 max-w-4xl">
      <div className="flex items-center gap-4 mb-6">
        <Link href="/crm">
          <Button variant="ghost" size="sm">
            <ArrowLeft className="w-4 h-4 mr-2" />
            Back
          </Button>
        </Link>
        <h1 className="text-3xl font-bold">Settings</h1>
      </div>

      {/* AI Prompt Management */}
      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <Sparkles className="w-5 h-5 text-neutral-800 dark:text-neutral-200" />
            <CardTitle>AI Prompt Settings</CardTitle>
          </div>
          <CardDescription>
            Customize the AI prompt used for content generation
          </CardDescription>
        </CardHeader>
        <CardContent>
          {promptLoading ? (
            <div className="flex items-center justify-center p-8">
              <RefreshCw className="w-6 h-6 animate-spin text-muted-foreground" />
            </div>
          ) : (
            <div className="space-y-4">
              <div>
                <Label htmlFor="prompt">Custom Prompt</Label>
                <Textarea
                  id="prompt"
                  value={promptContent}
                  onChange={(e) => setPromptContent(e.target.value)}
                  placeholder="Enter your custom AI prompt..."
                  rows={10}
                  className="mt-2"
                />
              </div>
              <Button
                onClick={async () => {
                  setPromptSaving(true);
                  try {
                    const response = await fetch(`${apiBase}/api/crm/prompt`, {
                      method: "POST",
                      headers: {
                        ...(await getAuthHeadersAsync()),
                        "Content-Type": "application/json",
                      },
                      body: JSON.stringify({ content: promptContent }),
                    });

                    if (response.ok) {
                      alert("✅ AI Prompt saved successfully!");
                    } else {
                      alert("❌ Failed to save prompt");
                    }
                  } catch (error) {
                    console.error("Failed to save prompt:", error);
                    alert("❌ Failed to save prompt");
                  } finally {
                    setPromptSaving(false);
                  }
                }}
                disabled={promptSaving}
              >
                {promptSaving ? (
                  <>
                    <RefreshCw className="w-4 h-4 mr-2 animate-spin" />
                    Saving...
                  </>
                ) : (
                  <>
                    <Save className="w-4 h-4 mr-2" />
                    Save Prompt
                  </>
                )}
              </Button>
            </div>
          )}
        </CardContent>
      </Card>

        {/* Public Profile Management */}
        <Card className="mt-6">
          <CardHeader>
            <div className="flex items-center gap-2">
              <Globe className="w-5 h-5 text-neutral-800 dark:text-neutral-200" />
              <CardTitle>Public Profile</CardTitle>
            </div>
            <CardDescription>
              Create a shareable public profile page for clients
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-6">
            {profileLoading ? (
              <div className="flex items-center justify-center p-8">
                <RefreshCw className="w-6 h-6 animate-spin text-muted-foreground" />
              </div>
            ) : (
              <>
                {/* Public Toggle */}
                <div className="flex items-center justify-between p-4 bg-muted/50 rounded-lg">
                  <div>
                    <Label htmlFor="public_profile">Make Profile Public</Label>
                    <p className="text-xs text-muted-foreground mt-1">
                      Allow your profile to be viewed by anyone with the link
                    </p>
                  </div>
                  <input
                    id="public_profile"
                    type="checkbox"
                    checked={publicProfile.public}
                    onChange={(e) =>
                      setPublicProfile({ ...publicProfile, public: e.target.checked })
                    }
                    className="w-5 h-5"
                  />
                </div>

                {/* Profile URL */}
                {publicProfile.public && publicProfile.slug && (
                  <div className="p-4 bg-neutral-50 border border-neutral-300 rounded-lg">
                    <Label className="text-neutral-800 font-semibold">Your Profile URL:</Label>
                    <p className="text-neutral-700 mt-1 break-all">
                      {publicProfile.profile_url || `https://legalindia.ai/lawyer/${publicProfile.slug}`}
                    </p>
                  </div>
                )}

                    {/* Photo Upload */}
                    <div className="space-y-2">
                      <Label>Profile Photo</Label>
                      <div className="flex items-center gap-4">
                        {publicProfile.photo_url && (
                          <img
                            src={`${apiBase}${publicProfile.photo_url}`}
                            alt="Profile"
                            className="w-24 h-24 rounded-full object-cover border-2"
                            onError={(e) => {
                              e.currentTarget.style.display = 'none';
                            }}
                          />
                        )}
                        <div className="flex-1">
                          <div className="flex items-center gap-3 flex-wrap">
                            <input
                              type="file"
                              accept="image/jpeg,image/jpg,image/png"
                              onChange={handlePhotoUpload}
                              className="hidden"
                              id="photo-upload"
                              disabled={photoUploadStatus.uploading}
                            />
                            <label htmlFor="photo-upload">
                              <Button 
                                variant="outline" 
                                asChild
                                disabled={photoUploadStatus.uploading}
                              >
                                <span className="cursor-pointer flex items-center">
                                  {photoUploadStatus.uploading ? (
                                    <>
                                      <RefreshCw className="w-4 h-4 mr-2 animate-spin" />
                                      Uploading...
                                    </>
                                  ) : (
                                    <>
                                      <Upload className="w-4 h-4 mr-2" />
                                      {publicProfile.photo_url ? "Change Photo" : "Upload Photo"}
                                    </>
                                  )}
                                </span>
                              </Button>
                            </label>
                            
                            {/* Status indicators */}
                            {photoUploadStatus.uploading && photoUploadStatus.message && (
                              <span className="text-sm text-neutral-600 flex items-center gap-2">
                                <RefreshCw className="w-4 h-4 animate-spin" />
                                {photoUploadStatus.message}
                              </span>
                            )}
                            {photoUploadStatus.success && (
                              <span className="text-sm text-neutral-600 flex items-center gap-2">
                                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                                </svg>
                                {photoUploadStatus.message || "Upload successful!"}
                              </span>
                            )}
                            {photoUploadStatus.error && (
                              <span className="text-sm text-neutral-600 flex items-center gap-2">
                                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                                </svg>
                                {photoUploadStatus.error}
                              </span>
                            )}
                          </div>
                          {photoUploadStatus.message && !photoUploadStatus.uploading && (
                            <p className="text-xs text-muted-foreground mt-1">{photoUploadStatus.message}</p>
                          )}
                        </div>
                      </div>
                    </div>

                    {/* Slug */}
                    <div className="space-y-2">
                      <Label htmlFor="slug">Profile URL Slug</Label>
                      <div className="flex gap-2">
                        <Input
                          id="slug"
                          value={publicProfile.slug}
                          onChange={(e) =>
                            setPublicProfile({ ...publicProfile, slug: e.target.value })
                          }
                          placeholder="your-name-city"
                        />
                        <Button onClick={generateSlug} variant="outline">
                          Generate
                        </Button>
                      </div>
                      {publicProfile.slug && (
                        <p className="text-xs text-muted-foreground">
                          URL: legalindia.ai/lawyer/{publicProfile.slug}
                        </p>
                      )}
                    </div>

                    {/* Bio */}
                    <div className="space-y-2">
                      <Label htmlFor="bio">Bio</Label>
                      <Textarea
                        id="bio"
                        value={publicProfile.bio}
                        onChange={(e) =>
                          setPublicProfile({ ...publicProfile, bio: e.target.value })
                        }
                        placeholder="Tell clients about your expertise and experience..."
                        rows={5}
                      />
                    </div>

                    {/* Practice Areas */}
                    <div className="space-y-2">
                      <Label>Practice Areas</Label>
                      <div className="flex gap-2 mb-2">
                        <Input
                          value={practiceAreaInput}
                          onChange={(e) => setPracticeAreaInput(e.target.value)}
                          placeholder="e.g., Property Law"
                          onKeyPress={(e) => {
                            if (e.key === "Enter") {
                              e.preventDefault();
                              if (practiceAreaInput.trim()) {
                                setPublicProfile({
                                  ...publicProfile,
                                  practice_areas: [...publicProfile.practice_areas, practiceAreaInput.trim()],
                                });
                                setPracticeAreaInput("");
                              }
                            }
                          }}
                        />
                        <Button
                          onClick={() => {
                            if (practiceAreaInput.trim()) {
                              setPublicProfile({
                                ...publicProfile,
                                practice_areas: [...publicProfile.practice_areas, practiceAreaInput.trim()],
                              });
                              setPracticeAreaInput("");
                            }
                          }}
                        >
                          Add
                        </Button>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {publicProfile.practice_areas.map((area, idx) => (
                          <span
                            key={idx}
                            className="px-3 py-1 bg-neutral-100 dark:bg-neutral-800 text-neutral-800 dark:text-neutral-200 rounded-full text-sm flex items-center gap-2"
                          >
                            {area}
                            <button
                              onClick={() => {
                                setPublicProfile({
                                  ...publicProfile,
                                  practice_areas: publicProfile.practice_areas.filter((_, i) => i !== idx),
                                });
                              }}
                              className="hover:text-neutral-800 dark:text-neutral-200/70"
                            >
                              ×
                            </button>
                          </span>
                        ))}
                      </div>
                    </div>

                    {/* Languages */}
                    <div className="space-y-2">
                      <Label>Languages Spoken</Label>
                      <div className="flex gap-2 mb-2">
                        <Input
                          value={languageInput}
                          onChange={(e) => setLanguageInput(e.target.value)}
                          placeholder="e.g., English"
                          onKeyPress={(e) => {
                            if (e.key === "Enter") {
                              e.preventDefault();
                              if (languageInput.trim()) {
                                setPublicProfile({
                                  ...publicProfile,
                                  languages: [...publicProfile.languages, languageInput.trim()],
                                });
                                setLanguageInput("");
                              }
                            }
                          }}
                        />
                        <Button
                          onClick={() => {
                            if (languageInput.trim()) {
                              setPublicProfile({
                                ...publicProfile,
                                languages: [...publicProfile.languages, languageInput.trim()],
                              });
                              setLanguageInput("");
                            }
                          }}
                        >
                          Add
                        </Button>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {publicProfile.languages.map((lang, idx) => (
                          <span
                            key={idx}
                            className="px-3 py-1 bg-neutral-100 dark:bg-neutral-800 text-neutral-800 dark:text-neutral-200 rounded-full text-sm flex items-center gap-2"
                          >
                            {lang}
                            <button
                              onClick={() => {
                                setPublicProfile({
                                  ...publicProfile,
                                  languages: publicProfile.languages.filter((_, i) => i !== idx),
                                });
                              }}
                              className="hover:text-neutral-800 dark:text-neutral-200/70"
                            >
                              ×
                            </button>
                          </span>
                        ))}
                      </div>
                    </div>

                    {/* Years of Experience */}
                    <div className="space-y-2">
                      <Label htmlFor="experience">Years of Experience</Label>
                      <Input
                        id="experience"
                        type="number"
                        value={publicProfile.years_of_experience}
                        onChange={(e) =>
                          setPublicProfile({ ...publicProfile, years_of_experience: e.target.value })
                        }
                        placeholder="e.g., 5"
                      />
                    </div>

                    {/* Designation */}
                    <div className="space-y-2">
                      <Label htmlFor="designation">Designation</Label>
                      <Input
                        id="designation"
                        value={publicProfile.designation}
                        onChange={(e) =>
                          setPublicProfile({ ...publicProfile, designation: e.target.value })
                        }
                        placeholder="e.g., Senior Advocate"
                      />
                    </div>

                    {/* Address */}
                    <div className="space-y-4">
                      <Label>Address</Label>
                      <div className="grid grid-cols-2 gap-4">
                        <div>
                          <Label htmlFor="street">Street</Label>
                          <Input
                            id="street"
                            value={publicProfile.address.street}
                            onChange={(e) =>
                              setPublicProfile({
                                ...publicProfile,
                                address: { ...publicProfile.address, street: e.target.value },
                              })
                            }
                            placeholder="Street address"
                          />
                        </div>
                        <div>
                          <Label htmlFor="city">City</Label>
                          <Input
                            id="city"
                            value={publicProfile.address.city}
                            onChange={(e) =>
                              setPublicProfile({
                                ...publicProfile,
                                address: { ...publicProfile.address, city: e.target.value },
                              })
                            }
                            placeholder="City"
                          />
                        </div>
                        <div>
                          <Label htmlFor="state">State</Label>
                          <Input
                            id="state"
                            value={publicProfile.address.state}
                            onChange={(e) =>
                              setPublicProfile({
                                ...publicProfile,
                                address: { ...publicProfile.address, state: e.target.value },
                              })
                            }
                            placeholder="State"
                          />
                        </div>
                        <div>
                          <Label htmlFor="pincode">Pincode</Label>
                          <Input
                            id="pincode"
                            value={publicProfile.address.pincode}
                            onChange={(e) =>
                              setPublicProfile({
                                ...publicProfile,
                                address: { ...publicProfile.address, pincode: e.target.value },
                              })
                            }
                            placeholder="Pincode"
                          />
                        </div>
                      </div>
                      <Button onClick={geocodeAddress} variant="outline" size="sm">
                        <MapPin className="w-4 h-4 mr-2" />
                        Geocode Address
                      </Button>
                    </div>

                    {/* Contact Visibility */}
                    <div className="space-y-4">
                      <Label>Contact Information Visibility</Label>
                      <div className="space-y-2">
                        <div className="flex items-center gap-2">
                          <input
                            type="checkbox"
                            id="show_phone"
                            checked={publicProfile.show_phone}
                            onChange={(e) =>
                              setPublicProfile({ ...publicProfile, show_phone: e.target.checked })
                            }
                            className="w-4 h-4"
                          />
                          <Label htmlFor="show_phone">Show Phone Number</Label>
                        </div>
                        <div className="flex items-center gap-2">
                          <input
                            type="checkbox"
                            id="show_email"
                            checked={publicProfile.show_email}
                            onChange={(e) =>
                              setPublicProfile({ ...publicProfile, show_email: e.target.checked })
                            }
                            className="w-4 h-4"
                          />
                          <Label htmlFor="show_email">Show Email Address</Label>
                        </div>
                      </div>
                    </div>

                    {/* Save Button */}
                    <Button
                      onClick={savePublicProfile}
                      disabled={profileSaving}
                      className="w-full"
                      size="lg"
                    >
                      {profileSaving ? (
                        <>
                          <RefreshCw className="w-4 h-4 mr-2 animate-spin" />
                          Saving...
                        </>
                      ) : (
                        <>
                          <Save className="w-4 h-4 mr-2" />
                          Save Public Profile
                        </>
                      )}
                    </Button>
              </>
            )}
          </CardContent>
        </Card>
    </div>
  );
}

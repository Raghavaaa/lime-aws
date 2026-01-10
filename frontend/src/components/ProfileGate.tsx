/**
 * A) Authentication & Profile Gate
 * Profile completion gate - Full Name, Phone, City (required) + Privacy Policy
 */

"use client";

import { useState, useEffect } from "react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useApi } from "@/hooks/useApi";
import { getCurrentUser, setAuthToken, getAuthToken } from "@/lib/auth";

interface ProfileGateProps {
  onComplete: () => void;
}

const COUNTRY_CODES = [
  { code: "+91", country: "India", flag: "🇮🇳" },
  { code: "+1", country: "USA/Canada", flag: "🇺🇸" },
  { code: "+44", country: "UK", flag: "🇬🇧" },
  { code: "+61", country: "Australia", flag: "🇦🇺" },
  { code: "+971", country: "UAE", flag: "🇦🇪" },
  { code: "+65", country: "Singapore", flag: "🇸🇬" },
];

const INDIAN_CITIES = [
  "Mumbai", "Delhi", "Bangalore", "Hyderabad", "Chennai", "Kolkata", "Pune",
  "Ahmedabad", "Jaipur", "Lucknow", "Chandigarh", "Bhopal", "Indore", "Nagpur",
  "Kochi", "Coimbatore", "Vadodara", "Surat", "Rajkot", "Other"
];

export default function ProfileGate({ onComplete }: ProfileGateProps) {
  const user = getCurrentUser();
  const { get, post, isSignedIn } = useApi();
  const [step, setStep] = useState<"profile" | "privacy">("profile");
  const [fullName, setFullName] = useState(user?.full_name || "");
  const [countryCode, setCountryCode] = useState("+91");
  const [phone, setPhone] = useState(user?.phone?.replace(/^\+\d+/, "") || "");
  const [city, setCity] = useState("");
  const [designation, setDesignation] = useState("");
  const [privacyAccepted, setPrivacyAccepted] = useState(false);
  const [termsAccepted, setTermsAccepted] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isChecking, setIsChecking] = useState(true);

  // Check if profile is already complete on mount
  useEffect(() => {
    const checkProfile = async () => {
      if (!isSignedIn) {
        setIsChecking(false);
        return;
      }
      try {
        const response = await get("/api/crm/me");
        if (response.success && response.data) {
          const data = response.data;
          if (data.profile_complete && data.full_name && data.phone) {
            // Profile already complete, update local storage and complete
            const token = getAuthToken();
            if (token && user) {
              setAuthToken(token, {
                ...user,
                full_name: data.full_name,
                phone: data.phone,
                profile_complete: true,
              });
            }
            onComplete();
            return;
          }
          // Extract country code from phone if present
          if (data.phone) {
            const phoneMatch = data.phone.match(/^(\+\d+)(.*)/);
            if (phoneMatch) {
              setCountryCode(phoneMatch[1]);
              setPhone(phoneMatch[2]);
            } else {
              setPhone(data.phone);
            }
          }
          if (data.full_name) {
            setFullName(data.full_name);
          }
        }
      } catch (err) {
        console.error("Error checking profile:", err);
      } finally {
        setIsChecking(false);
      }
    };
    checkProfile();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isSignedIn]);

  function handleProfileNext() {
    if (!fullName.trim()) {
      setError("Full name is required");
      return;
    }
    if (!phone.trim()) {
      setError("Phone number is required");
      return;
    }
    if (!city) {
      setError("City is required");
      return;
    }

    // Validate phone number (10 digits for India, adjust for other countries)
    const phoneDigits = phone.replace(/\D/g, "");
    if (countryCode === "+91" && phoneDigits.length !== 10) {
      setError("Phone number must be exactly 10 digits");
      return;
    }
    if (phoneDigits.length < 8 || phoneDigits.length > 15) {
      setError("Phone number must be between 8-15 digits");
      return;
    }

    setError(null);
    setStep("privacy");
  }

  async function handleSubmit() {
    if (!privacyAccepted || !termsAccepted) {
      setError("Please accept the privacy policy and terms of service");
      return;
    }

    setIsSubmitting(true);
    setError(null);

    try {
      const fullPhone = `${countryCode}${phone.replace(/\D/g, "")}`;

      const response = await post("/api/crm/complete-profile", {
        full_name: fullName.trim(),
        phone: fullPhone,
        city: city,
        designation: designation.trim() || null,
        privacy_accepted: true,
        terms_accepted: true,
      });

      if (!response.success) {
        const errorMsg = response.error || "Failed to complete profile";

        if (errorMsg.toLowerCase().includes("phone") &&
            (errorMsg.toLowerCase().includes("exist") || errorMsg.toLowerCase().includes("duplicate"))) {
          setError("This phone number is already registered. Please use a different number.");
          setStep("profile");
        } else {
          setError(errorMsg);
        }
        return;
      }

      const data = response.data;

      const token = getAuthToken();
      if (token && user) {
        setAuthToken(token, {
          ...user,
          full_name: data.full_name,
          phone: data.phone,
          city: city,
          profile_complete: true,
        });
      }

      onComplete();
    } catch (err: any) {
      setError(err.message || "Failed to complete profile");
    } finally {
      setIsSubmitting(false);
    }
  }

  if (isChecking) {
    return (
      <div className="min-h-screen flex items-center justify-center crm-container px-4">
        <div className="text-center">
          <div className="inline-block animate-spin rounded-full h-8 w-8 border-b-2 border-primary"></div>
          <p className="mt-4 text-muted-foreground text-sm">Checking profile...</p>
        </div>
      </div>
    );
  }

  // Step 1: Profile Information
  if (step === "profile") {
    return (
      <div className="min-h-screen flex items-center justify-center bg-black px-4">
        <Card className="w-full max-w-sm p-0 bg-neutral-900 border-neutral-800">
          <CardHeader className="px-5 pt-5 pb-3">
            <CardTitle className="text-base text-neutral-100">Complete Your Profile</CardTitle>
            <CardDescription className="text-xs text-neutral-400">
              Required to access LegalIndia
            </CardDescription>
          </CardHeader>
          <CardContent className="px-5 pb-5 space-y-3">
            {error && (
              <div className="p-2.5 bg-red-900/20 text-red-400 rounded-md text-xs border border-red-800/30">
                {error}
              </div>
            )}

            <div className="space-y-1.5">
              <Label htmlFor="full_name" className="text-xs text-neutral-300">
                Full Name
              </Label>
              <Input
                id="full_name"
                value={fullName}
                onChange={(e) => {
                  setFullName(e.target.value);
                  setError(null);
                }}
                placeholder="Your full legal name"
                disabled={isSubmitting}
                required
                className="h-9 text-sm bg-neutral-800 border-neutral-700 text-neutral-100 placeholder:text-neutral-500"
                autoFocus
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="phone" className="text-xs text-neutral-300">
                Phone Number
              </Label>
              <div className="flex gap-1.5">
                <Select value={countryCode} onValueChange={setCountryCode} disabled={isSubmitting}>
                  <SelectTrigger className="w-24 h-9 text-xs flex-shrink-0 bg-neutral-800 border-neutral-700 text-neutral-100">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent className="bg-neutral-800 border-neutral-700">
                    {COUNTRY_CODES.map((cc) => (
                      <SelectItem key={cc.code} value={cc.code} className="text-xs text-neutral-100">
                        {cc.flag} {cc.code}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <Input
                  id="phone"
                  type="tel"
                  value={phone}
                  onChange={(e) => {
                    const value = e.target.value.replace(/\D/g, "");
                    setPhone(value);
                    setError(null);
                  }}
                  placeholder={countryCode === "+91" ? "9876543210" : "Phone number"}
                  disabled={isSubmitting}
                  required
                  className="flex-1 h-9 text-sm bg-neutral-800 border-neutral-700 text-neutral-100 placeholder:text-neutral-500"
                  maxLength={15}
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="city" className="text-xs text-neutral-300">
                City
              </Label>
              <Select value={city} onValueChange={setCity} disabled={isSubmitting}>
                <SelectTrigger className="h-9 text-sm bg-neutral-800 border-neutral-700 text-neutral-100">
                  <SelectValue placeholder="Select your city" />
                </SelectTrigger>
                <SelectContent className="bg-neutral-800 border-neutral-700 max-h-60">
                  {INDIAN_CITIES.map((c) => (
                    <SelectItem key={c} value={c} className="text-sm text-neutral-100">
                      {c}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="designation" className="text-xs text-neutral-300">
                Designation <span className="text-neutral-500">(optional)</span>
              </Label>
              <Input
                id="designation"
                value={designation}
                onChange={(e) => setDesignation(e.target.value)}
                placeholder="e.g., Advocate, Legal Consultant"
                disabled={isSubmitting}
                className="h-9 text-sm bg-neutral-800 border-neutral-700 text-neutral-100 placeholder:text-neutral-500"
              />
            </div>

            <Button
              onClick={handleProfileNext}
              className="w-full h-9 text-sm bg-neutral-700 hover:bg-neutral-600 text-white"
              disabled={!fullName.trim() || !phone.trim() || !city}
            >
              Continue
            </Button>
          </CardContent>
        </Card>
      </div>
    );
  }

  // Step 2: Privacy Policy Acceptance
  return (
    <div className="min-h-screen flex items-center justify-center bg-black px-4">
      <Card className="w-full max-w-sm p-0 bg-neutral-900 border-neutral-800">
        <CardHeader className="px-5 pt-5 pb-3">
          <CardTitle className="text-base text-neutral-100">Privacy & Terms</CardTitle>
          <CardDescription className="text-xs text-neutral-400">
            Please review and accept to continue
          </CardDescription>
        </CardHeader>
        <CardContent className="px-5 pb-5 space-y-4">
          {error && (
            <div className="p-2.5 bg-red-900/20 text-red-400 rounded-md text-xs border border-red-800/30">
              {error}
            </div>
          )}

          <div className="space-y-3">
            <div className="flex items-start gap-3">
              <Checkbox
                id="privacy"
                checked={privacyAccepted}
                onCheckedChange={(checked) => {
                  setPrivacyAccepted(checked as boolean);
                  setError(null);
                }}
                className="mt-0.5 border-neutral-600 data-[state=checked]:bg-neutral-600"
              />
              <label htmlFor="privacy" className="text-xs text-neutral-300 leading-relaxed cursor-pointer">
                I have read and agree to the{" "}
                <a href="/privacy" target="_blank" className="text-neutral-100 underline hover:text-white">
                  Privacy Policy
                </a>
                . I understand how my data will be collected, used, and protected.
              </label>
            </div>

            <div className="flex items-start gap-3">
              <Checkbox
                id="terms"
                checked={termsAccepted}
                onCheckedChange={(checked) => {
                  setTermsAccepted(checked as boolean);
                  setError(null);
                }}
                className="mt-0.5 border-neutral-600 data-[state=checked]:bg-neutral-600"
              />
              <label htmlFor="terms" className="text-xs text-neutral-300 leading-relaxed cursor-pointer">
                I agree to the{" "}
                <a href="/terms" target="_blank" className="text-neutral-100 underline hover:text-white">
                  Terms of Service
                </a>
                . I understand that my use of LegalIndia is subject to these terms.
              </label>
            </div>
          </div>

          <div className="flex gap-2 pt-2">
            <Button
              variant="outline"
              onClick={() => setStep("profile")}
              className="flex-1 h-9 text-sm border-neutral-700 text-neutral-300 hover:bg-neutral-800 hover:text-white"
              disabled={isSubmitting}
            >
              Back
            </Button>
            <Button
              onClick={handleSubmit}
              className="flex-1 h-9 text-sm bg-neutral-700 hover:bg-neutral-600 text-white"
              disabled={isSubmitting || !privacyAccepted || !termsAccepted}
            >
              {isSubmitting ? "Completing..." : "Complete Setup"}
            </Button>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

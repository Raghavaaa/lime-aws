"use client";

import { useEffect, useState } from "react";
import { useUser, useAuth } from "@clerk/nextjs";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";

export default function AuthCheck() {
  const { isLoaded, isSignedIn, user } = useUser();
  const { getToken } = useAuth();
  const router = useRouter();
  const [checking, setChecking] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    async function checkRegistrationStatus() {
      if (!isLoaded) return;

      if (!isSignedIn) {
        router.push("/login");
        return;
      }

      try {
        // Get token from Clerk
        const token = await getToken();

        if (!token) {
          console.error("No token available");
          router.push("/login");
          return;
        }

        // Check registration status from backend
        const response = await fetch(
          `${process.env.NEXT_PUBLIC_API_URL || "http://localhost:1001"}/api/auth/registration-status`,
          {
            headers: {
              Authorization: `Bearer ${token}`,
            },
          }
        );

        if (!response.ok) {
          console.error("Registration status check failed:", response.status);
          // Fallback to Clerk metadata check
          const onboardingComplete = user?.unsafeMetadata?.onboarding_complete;
          if (onboardingComplete) {
            router.push("/crm");
          } else {
            router.push("/register");
          }
          return;
        }

        const data = await response.json();
        console.log("Registration status:", data);

        if (data.onboarding_complete) {
          // Update Clerk metadata if linked
          if (data.linked && user) {
            try {
              await user.update({
                unsafeMetadata: {
                  ...user.unsafeMetadata,
                  onboarding_complete: true,
                },
              });
            } catch (e) {
              console.warn("Could not update Clerk metadata:", e);
            }
          }
          router.push("/crm");
        } else {
          router.push("/register");
        }
      } catch (err) {
        console.error("Error checking registration:", err);
        setError("Failed to check registration status");
        // Fallback to register
        setTimeout(() => router.push("/register"), 2000);
      }
    }

    checkRegistrationStatus();
  }, [isLoaded, isSignedIn, user, router, getToken]);

  return (
    <div className="min-h-screen bg-black flex flex-col items-center justify-center gap-4">
      <Loader2 className="w-8 h-8 animate-spin text-white" />
      {error && <p className="text-red-400 text-sm">{error}</p>}
    </div>
  );
}

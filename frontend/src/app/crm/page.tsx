/**
 * B) Global Layout & Navigation
 * Main CRM page - Three-panel layout with Clerk auth
 */

"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth, useUser } from "@clerk/nextjs";
import { apiBase } from "@/lib/config";
import { saveUser } from "@/lib/auth";
import ProfileGate from "@/components/ProfileGate";
import TopBar from "@/components/crm/TopBar";
import WorkArea from "@/components/crm/WorkArea";
import HistoryPane from "@/components/crm/HistoryPane";
import FloatingNotes from "@/components/crm/FloatingNotes";

export default function CRMPage() {
  const router = useRouter();
  const { isLoaded, isSignedIn, getToken } = useAuth();
  const { user } = useUser();
  const [showProfileGate, setShowProfileGate] = useState(false);
  const [isChecking, setIsChecking] = useState(true);
  const [lawyerProfile, setLawyerProfile] = useState<any>(null);

  useEffect(() => {
    const checkAuth = async () => {
      // Wait for Clerk to load
      if (!isLoaded) return;

      // Redirect to login if not signed in
      if (!isSignedIn) {
        router.push("/login");
        return;
      }

      // Get token and fetch lawyer profile
      try {
        const token = await getToken();
        if (!token) {
          router.push("/login");
          return;
        }

        const response = await fetch(`${apiBase}/api/crm/me`, {
          headers: {
            "Authorization": `Bearer ${token}`,
            "Content-Type": "application/json",
          },
        });

        if (response.ok) {
          const data = await response.json();
          setLawyerProfile(data);

          // Save to localStorage for other components
          saveUser({
            id: data.clerk_user_id,
            email: data.email,
            full_name: data.full_name,
            phone: data.phone,
            profile_complete: data.profile_complete,
          });

          // Show profile gate if profile not complete
          if (!data.profile_complete) {
            setShowProfileGate(true);
          }
        } else if (response.status === 401) {
          router.push("/login");
          return;
        }
      } catch (error) {
        console.error("Error fetching profile:", error);
      }

      setIsChecking(false);
    };

    checkAuth();
  }, [isLoaded, isSignedIn, getToken, router]);

  // Show loading while checking auth
  if (!isLoaded || isChecking) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-gray-50 dark:bg-neutral-900">
        <div className="text-center">
          <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-gray-900 dark:border-white mx-auto"></div>
          <p className="mt-4 text-gray-600 dark:text-gray-400">Loading...</p>
        </div>
      </div>
    );
  }

  // Show profile gate if needed
  if (showProfileGate) {
    return (
      <ProfileGate
        onComplete={() => {
          setShowProfileGate(false);
          // Refresh profile data
          window.location.reload();
        }}
      />
    );
  }

  return (
    <div className="h-screen overflow-hidden flex flex-col crm-container relative transition-colors duration-300">
      {/* Watermark Background */}
      <div className="absolute inset-0 z-0 pointer-events-none overflow-hidden">
        <div 
          className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 opacity-[0.02] dark:opacity-[0.03] w-[800px] h-[800px]"
          style={{
            backgroundImage: 'url(/logo0.png)',
            backgroundSize: 'contain',
            backgroundRepeat: 'no-repeat',
            backgroundPosition: 'center',
            filter: 'grayscale(1) contrast(0.5)',
          }}
        />
      </div>
      
      {/* Content */}
      <div className="relative z-10 flex flex-col h-full">
        <TopBar />
        <div className="flex-1 flex overflow-hidden">
          <WorkArea />
          <HistoryPane />
        </div>
        <FloatingNotes />
      </div>
    </div>
  );
}

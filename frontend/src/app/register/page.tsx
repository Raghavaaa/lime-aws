"use client";

import React, { useState, useEffect, Suspense } from "react";
import { useSignUp, useUser, useAuth } from "@clerk/nextjs";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { Loader2, ArrowRight, Check } from "lucide-react";
import * as Dialog from "@radix-ui/react-dialog";
import * as Checkbox from "@radix-ui/react-checkbox";

function RegisterContent() {
  const { isLoaded: isSignUpLoaded, signUp, setActive } = useSignUp();
  const { isLoaded: isUserLoaded, user } = useUser();
  const { getToken } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();

  const [formData, setFormData] = useState({
    email: "",
    fullName: "",
    phone: "",
    state: "",
    city: "",
  });

  const [otp, setOtp] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [showTermsModal, setShowTermsModal] = useState(false);
  const [termsAccepted, setTermsAccepted] = useState({
    terms: false,
    privacy: false,
  });
  const [verifying, setVerifying] = useState(false);

  // Redirect if already onboarded
  useEffect(() => {
    if (isUserLoaded && user?.unsafeMetadata?.onboarding_complete) {
      router.push("/crm");
    }
  }, [isUserLoaded, user, router]);

  // Initialize form with query param or user data (for OAuth users)
  useEffect(() => {
    if (isUserLoaded && user) {
      // OAuth user - pre-fill with their info
      const fullName = [user.firstName, user.lastName].filter(Boolean).join(" ");
      setFormData((prev) => ({
        ...prev,
        email: user.primaryEmailAddress?.emailAddress || "",
        fullName: fullName || "",
      }));
    } else {
      // Check for email query param
      const emailParam = searchParams.get("email");
      if (emailParam) {
        setFormData((prev) => ({ ...prev, email: emailParam }));
      }
    }
  }, [isUserLoaded, user, searchParams]);

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setFormData({ ...formData, [e.target.name]: e.target.value });
  };

  const handleFormSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    
    // Validate all fields
    if (!formData.fullName || !formData.phone || !formData.state || !formData.city) {
      setError("Please fill in all fields");
      return;
    }

    // Validate phone number format
    const phoneRegex = /^[+]?[(]?[0-9]{1,4}[)]?[-\s.]?[(]?[0-9]{1,4}[)]?[-\s.]?[0-9]{1,9}$/;
    if (!phoneRegex.test(formData.phone)) {
      setError("Please enter a valid phone number");
      return;
    }

    // Show terms modal
    setShowTermsModal(true);
  };

  const handleTermsSubmit = async () => {
    if (!termsAccepted.terms || !termsAccepted.privacy) {
      setError("Please accept both Terms & Conditions and Privacy Policy");
      return;
    }

    setShowTermsModal(false);
    setLoading(true);
    setError("");

    try {
      if (user) {
        // OAuth User Flow: Call backend to validate phone uniqueness and complete registration
        const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:1001'}/api/auth/complete-registration`, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${await getToken()}`
          },
          body: JSON.stringify({
            phone: formData.phone,
            state: formData.state,
            city: formData.city,
          }),
        });

        const data = await response.json();

        if (!response.ok) {
          throw new Error(data.detail || 'Registration failed');
        }

        router.push("/crm");
      } else {
        // New Email User Flow: Create account
        if (!isSignUpLoaded) {
          setError("Sign up not ready. Please try again.");
          setLoading(false);
          return;
        }

        // Split full name into first and last name
        const nameParts = formData.fullName.trim().split(/\s+/);
        const firstName = nameParts[0] || "";
        const lastName = nameParts.slice(1).join(" ") || "";

        await signUp.create({
          emailAddress: formData.email,
          firstName: firstName,
          lastName: lastName || firstName, // Use firstName if no lastName provided
          unsafeMetadata: {
            phone: formData.phone,
            state: formData.state,
            city: formData.city,
            onboarding_complete: true,
          },
        });

        // Send verification email
        await signUp.prepareEmailAddressVerification({ strategy: "email_code" });
        setVerifying(true);
        setLoading(false);
      }
    } catch (err: any) {
      console.error("Registration error:", err);
      
      // Check for phone number uniqueness error
      const errorMessage = err.message || err.errors?.[0]?.message || "";
      if (errorMessage.toLowerCase().includes("phone")) {
        setError("This phone number is already registered. Please use a different number.");
      } else {
        setError(errorMessage || "Registration failed. Please try again.");
      }
      setLoading(false);
    }
  };

  const handleOTPSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");

    try {
      if (!signUp) {
        setError("Sign up not ready. Please try again.");
        setLoading(false);
        return;
      }

      const result = await signUp.attemptEmailAddressVerification({
        code: otp,
      });

      if (result.status === "complete") {
        await setActive({ session: result.createdSessionId });
        router.push("/crm");
      } else {
        setError("Verification incomplete. Please try again.");
        setLoading(false);
      }
    } catch (err: any) {
      console.error("OTP verification error:", err);
      setError(err.errors?.[0]?.message || "Invalid verification code");
      setLoading(false);
    }
  };

  if (!isSignUpLoaded || !isUserLoaded) {
    return (
      <div className="min-h-screen bg-black flex items-center justify-center">
        <Loader2 className="w-8 h-8 animate-spin text-white" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-black text-white font-sans flex flex-col relative overflow-hidden">
      {/* Background gradient - matching landing page */}
      <div className="absolute top-[20%] left-1/2 -translate-x-1/2 w-[800px] h-[800px] bg-[radial-gradient(circle,rgba(255,255,255,0.03)_0%,transparent_70%)] pointer-events-none" />

      {/* Navbar - matching landing page */}
      <nav className="fixed top-0 left-0 right-0 z-50 px-[5%] h-[72px] flex items-center justify-between backdrop-blur-xl border-b border-white/5 bg-black/80">
        <Link href="/" className="text-2xl font-semibold tracking-tight">
          LegalIndia<span className="text-gray-400 font-normal">.AI</span>
        </Link>
      </nav>

      {/* Content */}
      <main className="flex-1 flex flex-col justify-center items-center px-4 pt-[100px] pb-20 relative z-10">
        <div className="w-full max-w-md space-y-8 animate-fade-in">
          {/* Title */}
          <div className="text-center space-y-2">
            <h1 className="text-4xl font-semibold tracking-tight">
              {verifying ? "Verify Your Email" : "Complete Your Profile"}
            </h1>
            <p className="text-gray-400">
              {verifying ? "Enter the code we sent to your email" : "Just a few more details to get started"}
            </p>
          </div>

          {/* Form Card */}
          <div className="bg-white/5 border border-white/10 rounded-xl p-8 backdrop-blur-sm space-y-6">
            
            {!verifying ? (
              <form onSubmit={handleFormSubmit} className="space-y-4">
                {/* Email (read-only if pre-filled) */}
                <div>
                  <label htmlFor="email" className="block text-sm font-medium text-gray-300 mb-2">
                    Email Address
                  </label>
                  <input
                    id="email"
                    name="email"
                    type="email"
                    value={formData.email}
                    onChange={handleChange}
                    placeholder="you@example.com"
                    required
                    readOnly={!!user || !!searchParams.get("email")}
                    className="w-full px-4 py-3 bg-white/5 border border-white/20 rounded-md text-white placeholder-gray-500 focus:outline-none focus:border-white/40 focus:bg-white/10 transition-all read-only:opacity-60 read-only:cursor-not-allowed"
                  />
                </div>

                {/* Full Legal Name */}
                <div>
                  <label htmlFor="fullName" className="block text-sm font-medium text-gray-300 mb-2">
                    Full Legal Name
                  </label>
                  <input
                    id="fullName"
                    name="fullName"
                    type="text"
                    value={formData.fullName}
                    onChange={handleChange}
                    placeholder="John Doe"
                    required
                    className="w-full px-4 py-3 bg-white/5 border border-white/20 rounded-md text-white placeholder-gray-500 focus:outline-none focus:border-white/40 focus:bg-white/10 transition-all"
                  />
                </div>

                {/* Phone */}
                <div>
                  <label htmlFor="phone" className="block text-sm font-medium text-gray-300 mb-2">
                    Phone Number <span className="text-xs text-gray-500">(must be unique)</span>
                  </label>
                  <input
                    id="phone"
                    name="phone"
                    type="tel"
                    value={formData.phone}
                    onChange={handleChange}
                    placeholder="+91 98765 43210"
                    required
                    className="w-full px-4 py-3 bg-white/5 border border-white/20 rounded-md text-white placeholder-gray-500 focus:outline-none focus:border-white/40 focus:bg-white/10 transition-all"
                  />
                </div>

                {/* State */}
                <div>
                  <label htmlFor="state" className="block text-sm font-medium text-gray-300 mb-2">
                    State
                  </label>
                  <input
                    id="state"
                    name="state"
                    type="text"
                    value={formData.state}
                    onChange={handleChange}
                    placeholder="Maharashtra"
                    required
                    className="w-full px-4 py-3 bg-white/5 border border-white/20 rounded-md text-white placeholder-gray-500 focus:outline-none focus:border-white/40 focus:bg-white/10 transition-all"
                  />
                </div>

                {/* City */}
                <div>
                  <label htmlFor="city" className="block text-sm font-medium text-gray-300 mb-2">
                    City
                  </label>
                  <input
                    id="city"
                    name="city"
                    type="text"
                    value={formData.city}
                    onChange={handleChange}
                    placeholder="Mumbai"
                    required
                    className="w-full px-4 py-3 bg-white/5 border border-white/20 rounded-md text-white placeholder-gray-500 focus:outline-none focus:border-white/40 focus:bg-white/10 transition-all"
                  />
                </div>

                {error && (
                  <div className="text-sm text-red-400 bg-red-500/10 border border-red-500/20 rounded-md p-3">
                    {error}
                  </div>
                )}

                <button
                  type="submit"
                  disabled={loading}
                  className="w-full px-6 py-3 bg-white text-black rounded-md hover:bg-gray-300 transition-all font-medium flex items-center justify-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed hover:-translate-y-0.5 hover:shadow-[0_4px_20px_rgba(255,255,255,0.15)]"
                >
                  {loading ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      Processing...
                    </>
                  ) : (
                    <>
                      Continue
                      <ArrowRight className="w-4 h-4" />
                    </>
                  )}
                </button>

                <p className="text-center text-sm text-gray-400">
                  Already have an account?{" "}
                  <Link href="/login" className="text-white hover:underline">
                    Login
                  </Link>
                </p>
              </form>
            ) : (
              // OTP Verification View
              <form onSubmit={handleOTPSubmit} className="space-y-4">
                <div className="text-center space-y-2">
                  <p className="text-sm text-gray-300">
                    We sent a verification code to
                  </p>
                  <p className="text-sm font-medium text-white">{formData.email}</p>
                </div>

                <div>
                  <label htmlFor="otp" className="block text-sm font-medium text-gray-300 mb-2">
                    Verification Code
                  </label>
                  <input
                    id="otp"
                    type="text"
                    value={otp}
                    onChange={(e) => setOtp(e.target.value)}
                    placeholder="Enter 6-digit code"
                    maxLength={6}
                    required
                    className="w-full px-4 py-3 bg-white/5 border border-white/20 rounded-md text-white placeholder-gray-500 focus:outline-none focus:border-white/40 focus:bg-white/10 transition-all text-center text-lg tracking-widest"
                  />
                </div>

                {error && (
                  <div className="text-sm text-red-400 bg-red-500/10 border border-red-500/20 rounded-md p-3">
                    {error}
                  </div>
                )}

                <button
                  type="submit"
                  disabled={loading || otp.length !== 6}
                  className="w-full px-6 py-3 bg-white text-black rounded-md hover:bg-gray-300 transition-all font-medium flex items-center justify-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed hover:-translate-y-0.5 hover:shadow-[0_4px_20px_rgba(255,255,255,0.15)]"
                >
                  {loading ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      Verifying...
                    </>
                  ) : (
                    <>
                      Complete Registration
                      <Check className="w-4 h-4" />
                    </>
                  )}
                </button>
              </form>
            )}
          </div>
        </div>
      </main>

      {/* Terms & Privacy Modal */}
      <Dialog.Root open={showTermsModal} onOpenChange={setShowTermsModal}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 bg-black/80 backdrop-blur-sm animate-fade-in z-50" />
          <Dialog.Content className="fixed top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 bg-[#0a0a0a] border border-white/10 rounded-xl p-8 w-[90vw] max-w-md z-50 animate-fade-in">
            <Dialog.Title className="text-2xl font-semibold tracking-tight mb-4">
              Terms & Privacy
            </Dialog.Title>
            <Dialog.Description className="text-gray-400 text-sm mb-6">
              Please review and accept our terms and privacy policy to continue.
            </Dialog.Description>

            <div className="space-y-4 mb-6">
              {/* Terms Checkbox */}
              <label className="flex items-start gap-3 cursor-pointer group">
                <Checkbox.Root
                  checked={termsAccepted.terms}
                  onCheckedChange={(checked) =>
                    setTermsAccepted({ ...termsAccepted, terms: checked as boolean })
                  }
                  className="w-5 h-5 mt-0.5 flex items-center justify-center bg-white/5 border border-white/20 rounded group-hover:border-white/40 transition-all data-[state=checked]:bg-white data-[state=checked]:border-white"
                >
                  <Checkbox.Indicator>
                    <Check className="w-4 h-4 text-black" />
                  </Checkbox.Indicator>
                </Checkbox.Root>
                <div className="flex-1">
                  <span className="text-sm text-gray-300">
                    I accept the{" "}
                    <a href="#" className="text-white hover:underline">
                      Terms & Conditions
                    </a>
                  </span>
                </div>
              </label>

              {/* Privacy Checkbox */}
              <label className="flex items-start gap-3 cursor-pointer group">
                <Checkbox.Root
                  checked={termsAccepted.privacy}
                  onCheckedChange={(checked) =>
                    setTermsAccepted({ ...termsAccepted, privacy: checked as boolean })
                  }
                  className="w-5 h-5 mt-0.5 flex items-center justify-center bg-white/5 border border-white/20 rounded group-hover:border-white/40 transition-all data-[state=checked]:bg-white data-[state=checked]:border-white"
                >
                  <Checkbox.Indicator>
                    <Check className="w-4 h-4 text-black" />
                  </Checkbox.Indicator>
                </Checkbox.Root>
                <div className="flex-1">
                  <span className="text-sm text-gray-300">
                    I accept the{" "}
                    <a href="#" className="text-white hover:underline">
                      Privacy Policy
                    </a>
                  </span>
                </div>
              </label>
            </div>

            {error && (
              <div className="text-sm text-red-400 bg-red-500/10 border border-red-500/20 rounded-md p-3 mb-4">
                {error}
              </div>
            )}

            <div className="flex gap-3">
              <Dialog.Close asChild>
                <button className="flex-1 px-6 py-3 bg-white/5 border border-white/20 rounded-md hover:bg-white/10 transition-all text-sm font-medium">
                  Cancel
                </button>
              </Dialog.Close>
              <button
                onClick={handleTermsSubmit}
                disabled={!termsAccepted.terms || !termsAccepted.privacy || loading}
                className="flex-1 px-6 py-3 bg-white text-black rounded-md hover:bg-gray-300 transition-all text-sm font-medium disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-2"
              >
                {loading ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    Processing...
                  </>
                ) : (
                  "Proceed"
                )}
              </button>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
}

export default function RegisterPage() {
  return (
    <Suspense fallback={
      <div className="min-h-screen bg-black flex items-center justify-center">
        <Loader2 className="w-8 h-8 animate-spin text-white" />
      </div>
    }>
      <RegisterContent />
    </Suspense>
  );
}

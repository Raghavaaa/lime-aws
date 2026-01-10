"use client";

import React, { useState, useEffect } from "react";
import { useSignIn, useAuth } from "@clerk/nextjs";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { Loader2, ArrowRight, Mail } from "lucide-react";

// Custom Icons matching landing page style
const GoogleIcon = () => (
  <svg className="w-5 h-5" viewBox="0 0 24 24">
    <path
      d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
      fill="#4285F4"
    />
    <path
      d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
      fill="#34A853"
    />
    <path
      d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"
      fill="#FBBC05"
    />
    <path
      d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"
      fill="#EA4335"
    />
  </svg>
);

const AppleIcon = () => (
  <svg className="w-5 h-5" viewBox="0 0 24 24" fill="currentColor">
    <path d="M17.05 20.28c-.98.95-2.05.88-3.08.4-1.09-.5-2.08-.48-3.24 0-1.44.62-2.2.44-3.06-.4C2.79 15.25 3.51 7.59 9.05 7.31c1.35.07 2.29.74 3.08.74 1.18 0 2.45-1.64 3.98-1.64 1.29.05 2.55.57 3.43 1.48-3.09 1.83-2.57 5.54.53 6.79-.67 1.76-1.6 3.51-2.99 5.59l-.03.01zM12.03 7.25c-.15-2.23 1.66-4.07 3.74-4.25.29 2.58-2.34 4.5-3.74 4.25z" />
  </svg>
);

type AuthView = "options" | "email-input" | "otp-input";

export default function LoginPage() {
  const { isLoaded, signIn, setActive } = useSignIn();
  const { isSignedIn } = useAuth();
  const router = useRouter();

  const [view, setView] = useState<AuthView>("options");
  const [email, setEmail] = useState("");
  const [otp, setOtp] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  // Redirect if already signed in
  useEffect(() => {
    if (isLoaded && isSignedIn) {
      router.push("/auth-check");
    }
  }, [isLoaded, isSignedIn, router]);

  if (!isLoaded || isSignedIn) {
    return (
      <div className="min-h-screen bg-black flex items-center justify-center">
        <Loader2 className="w-8 h-8 animate-spin text-white" />
      </div>
    );
  }

  const handleOAuth = async (strategy: "oauth_google" | "oauth_apple") => {
    setLoading(true);
    setError("");
    
    try {
      await signIn.authenticateWithRedirect({
        strategy,
        redirectUrl: "/sso-callback",
        redirectUrlComplete: "/auth-check",
      });
    } catch (err: any) {
      console.error("OAuth error:", err);
      setError(err.errors?.[0]?.message || "Authentication failed");
      setLoading(false);
    }
  };

  const handleEmailSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");

    try {
      const signInAttempt = await signIn.create({
        identifier: email,
      });

      // Check if email code is supported (meaning account exists)
      const emailCodeFactor = signInAttempt.supportedFirstFactors?.find(
        (factor: any) => factor.strategy === "email_code"
      );

      if (emailCodeFactor) {
        // Account exists - send OTP
        await signIn.prepareFirstFactor({
          strategy: "email_code",
          emailAddressId: (emailCodeFactor as any).emailAddressId,
        });
        setView("otp-input");
        setLoading(false);
      } else {
        // Account doesn't exist
        setError("No account found with this email. Please register first.");
        setLoading(false);
      }
    } catch (err: any) {
      console.error("Email submit error:", err);
      
      if (err.errors?.[0]?.code === "form_identifier_not_found") {
        setError("No account found. Please register first.");
      } else {
        setError(err.errors?.[0]?.message || "An error occurred");
      }
      setLoading(false);
    }
  };

  const handleOTPSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");

    try {
      const signInAttempt = await signIn.attemptFirstFactor({
        strategy: "email_code",
        code: otp,
      });

      if (signInAttempt.status === "complete") {
        await setActive({ session: signInAttempt.createdSessionId });
        router.push("/auth-check");
      } else {
        setError("Verification incomplete. Please try again.");
        setLoading(false);
      }
    } catch (err: any) {
      console.error("OTP verification error:", err);
      setError(err.errors?.[0]?.message || "Invalid code");
      setLoading(false);
    }
  };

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
              Welcome Back
            </h1>
            <p className="text-gray-400">Sign in to continue to LegalIndia.AI</p>
          </div>

          {/* Auth Card */}
          <div className="bg-white/5 border border-white/10 rounded-xl p-8 backdrop-blur-sm space-y-6">
            
            {/* OPTIONS VIEW */}
            {view === "options" && (
              <div className="space-y-4">
                {/* Google Button */}
                <button
                  onClick={() => handleOAuth("oauth_google")}
                  disabled={loading}
                  className="w-full px-6 py-3 bg-white/10 border border-white/20 rounded-md hover:bg-white/15 hover:border-white/30 transition-all flex items-center justify-center gap-3 group disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  <GoogleIcon />
                  <span className="text-sm font-medium">Continue with Google</span>
                </button>

                {/* Apple Button */}
                <button
                  onClick={() => handleOAuth("oauth_apple")}
                  disabled={loading}
                  className="w-full px-6 py-3 bg-white/10 border border-white/20 rounded-md hover:bg-white/15 hover:border-white/30 transition-all flex items-center justify-center gap-3 group disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  <AppleIcon />
                  <span className="text-sm font-medium">Continue with Apple</span>
                </button>

                {/* Divider */}
                <div className="relative">
                  <div className="absolute inset-0 flex items-center">
                    <div className="w-full border-t border-white/10" />
                  </div>
                  <div className="relative flex justify-center text-xs">
                    <span className="px-2 bg-black/50 text-gray-400">or</span>
                  </div>
                </div>

                {/* Email Button */}
                <button
                  onClick={() => setView("email-input")}
                  disabled={loading}
                  className="w-full px-6 py-3 bg-white/10 border border-white/20 rounded-md hover:bg-white/15 hover:border-white/30 transition-all flex items-center justify-center gap-3 group disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  <Mail className="w-5 h-5" />
                  <span className="text-sm font-medium">Continue with Email</span>
                </button>

                {/* Error Message */}
                {error && (
                  <div className="text-sm text-red-400 text-center bg-red-500/10 border border-red-500/20 rounded-md p-3">
                    {error}
                  </div>
                )}

                {/* Register Link */}
                <p className="text-center text-sm text-gray-400">
                  Don't have an account?{" "}
                  <Link href="/register" className="text-white hover:underline">
                    Register
                  </Link>
                </p>
              </div>
            )}

            {/* EMAIL INPUT VIEW */}
            {view === "email-input" && (
              <div className="space-y-4">
                <button
                  onClick={() => {
                    setView("options");
                    setError("");
                  }}
                  className="text-sm text-gray-400 hover:text-white flex items-center gap-2"
                >
                  ← Back
                </button>

                <form onSubmit={handleEmailSubmit} className="space-y-4">
                  <div>
                    <label htmlFor="email" className="block text-sm font-medium text-gray-300 mb-2">
                      Email Address
                    </label>
                    <input
                      id="email"
                      type="email"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      placeholder="you@example.com"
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
                    disabled={loading || !email}
                    className="w-full px-6 py-3 bg-white text-black rounded-md hover:bg-gray-300 transition-all font-medium flex items-center justify-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed hover:-translate-y-0.5 hover:shadow-[0_4px_20px_rgba(255,255,255,0.15)]"
                  >
                    {loading ? (
                      <>
                        <Loader2 className="w-4 h-4 animate-spin" />
                        Sending code...
                      </>
                    ) : (
                      <>
                        Continue
                        <ArrowRight className="w-4 h-4" />
                      </>
                    )}
                  </button>
                </form>

                <p className="text-center text-sm text-gray-400">
                  Don't have an account?{" "}
                  <Link href={`/register${email ? `?email=${encodeURIComponent(email)}` : ""}`} className="text-white hover:underline">
                    Register
                  </Link>
                </p>
              </div>
            )}

            {/* OTP INPUT VIEW */}
            {view === "otp-input" && (
              <div className="space-y-4">
                <button
                  onClick={() => {
                    setView("email-input");
                    setOtp("");
                    setError("");
                  }}
                  className="text-sm text-gray-400 hover:text-white flex items-center gap-2"
                >
                  ← Back
                </button>

                <div className="text-center space-y-2">
                  <p className="text-sm text-gray-300">
                    We sent a verification code to
                  </p>
                  <p className="text-sm font-medium text-white">{email}</p>
                </div>

                <form onSubmit={handleOTPSubmit} className="space-y-4">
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
                        Verify & Continue
                        <ArrowRight className="w-4 h-4" />
                      </>
                    )}
                  </button>
                </form>
              </div>
            )}
          </div>
        </div>
      </main>
    </div>
  );
}

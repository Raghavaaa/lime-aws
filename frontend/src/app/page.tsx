"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { AnimatePresence } from "framer-motion";
import IntroAnimation from "@/components/landing/IntroAnimation";

export default function LandingPage() {
  const router = useRouter();
  const [scrolled, setScrolled] = useState(false);
  const [showIntro, setShowIntro] = useState(true);
  const [isChecking, setIsChecking] = useState(true);

  // Check intro status
  useEffect(() => {
    const hasSeen = sessionStorage.getItem("hasSeenIntro");
    if (hasSeen) {
      setShowIntro(false);
    }
    setIsChecking(false);
  }, []);

  const handleIntroComplete = () => {
    sessionStorage.setItem("hasSeenIntro", "true");
    setShowIntro(false);
  };

  useEffect(() => {
    const handleScroll = () => {
      setScrolled(window.scrollY > 50);
    };
    window.addEventListener("scroll", handleScroll);
    return () => window.removeEventListener("scroll", handleScroll);
  }, []);

  // Scroll reveal observer
  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("visible");
          }
        });
      },
      { threshold: 0.1, rootMargin: "0px 0px -50px 0px" }
    );

    document.querySelectorAll(".reveal").forEach((el) => observer.observe(el));
    return () => observer.disconnect();
  }, [isChecking]);

  if (isChecking) {
    return <div className="min-h-screen bg-black fixed inset-0 z-[200]" />;
  }

  return (
    <div className="min-h-screen bg-black text-white font-sans">
      <AnimatePresence mode="wait">
        {showIntro && <IntroAnimation onComplete={handleIntroComplete} />}
      </AnimatePresence>

      {/* TOPBAR */}
      <nav
        className={`fixed top-0 left-0 right-0 z-50 px-[5%] h-[72px] flex items-center justify-between backdrop-blur-xl border-b border-white/5 transition-all duration-300 ${
          scrolled ? "bg-black/95 h-16" : "bg-black/80"
        }`}
      >
        <Link href="/" className="text-2xl font-semibold tracking-tight">
          LegalIndia<span className="text-gray-400 font-normal">.AI</span>
        </Link>

        <div className="hidden md:flex items-center gap-8">
          <a href="#features" className="text-gray-400 hover:text-white text-sm transition-colors">
            Features
          </a>
          <a href="#how-it-works" className="text-gray-400 hover:text-white text-sm transition-colors">
            How it Works
          </a>
          <a href="#use-cases" className="text-gray-400 hover:text-white text-sm transition-colors">
            Use Cases
          </a>
        </div>

        <div className="hidden md:flex items-center gap-4">
          <Link
            href="/login"
            className="w-48 h-14 flex items-center justify-center text-base font-medium bg-neutral-800 text-white rounded-md hover:bg-neutral-700 transition-all hover:-translate-y-0.5 hover:shadow-[0_4px_20px_rgba(255,255,255,0.1)]"
          >
            Login
          </Link>
          <a
            href="#features"
            className="w-48 h-14 flex items-center justify-center text-base font-medium bg-white text-black rounded-md hover:bg-gray-300 transition-all hover:-translate-y-0.5 hover:shadow-[0_4px_20px_rgba(255,255,255,0.15)]"
          >
            Get Started
          </a>
        </div>
      </nav>

      {/* HERO SECTION */}
      <section className="min-h-screen flex flex-col justify-center items-center text-center px-[5%] pt-[120px] pb-20 relative overflow-hidden">
        {/* Background gradient */}
        <div className="absolute top-[20%] left-1/2 -translate-x-1/2 w-[800px] h-[800px] bg-[radial-gradient(circle,rgba(255,255,255,0.03)_0%,transparent_70%)] pointer-events-none" />

        <div className="inline-flex items-center gap-2 px-4 py-2 bg-white/5 border border-white/10 rounded-full text-sm text-gray-400 mb-8 animate-fade-in">
          <span className="w-1.5 h-1.5 bg-green-500 rounded-full animate-pulse" />
          Built for Indian Legal Professionals
        </div>

        <h1 className="text-5xl md:text-7xl font-semibold tracking-tight mb-6 animate-fade-in [animation-delay:200ms]">
          Legal Research.
          <br />
          <span className="bg-gradient-to-r from-white to-gray-400 bg-clip-text text-transparent">
            Redefined.
          </span>
        </h1>

        <p className="text-lg md:text-xl text-gray-400 max-w-[600px] mb-10 leading-relaxed animate-fade-in [animation-delay:400ms]">
          AI-powered legal intelligence built specifically for Indian law.
          Analyze cases, draft documents, and research precedents in seconds, not hours.
        </p>

        <div className="flex flex-col sm:flex-row gap-4 animate-fade-in [animation-delay:600ms]">
          <a
            href="#features"
            className="w-48 h-14 flex items-center justify-center text-base font-medium bg-white text-black rounded-md hover:bg-gray-300 transition-all hover:-translate-y-0.5 hover:shadow-[0_4px_20px_rgba(255,255,255,0.15)]"
          >
            Get Started
          </a>
          <Link
            href="/login"
            className="w-48 h-14 flex items-center justify-center text-base font-medium bg-neutral-800 text-white rounded-md hover:bg-neutral-700 transition-all hover:-translate-y-0.5 hover:shadow-[0_4px_20px_rgba(255,255,255,0.1)]"
          >
            Login
          </Link>
        </div>

        <div className="flex flex-col sm:flex-row gap-16 mt-20 animate-fade-in [animation-delay:800ms]">
          <div className="text-center">
            <div className="text-4xl font-semibold tracking-tight">50M+</div>
            <div className="text-sm text-gray-400 mt-1">Case Laws Indexed</div>
          </div>
          <div className="text-center">
            <div className="text-4xl font-semibold tracking-tight">&lt; 3s</div>
            <div className="text-sm text-gray-400 mt-1">Average Response</div>
          </div>
          <div className="text-center">
            <div className="text-4xl font-semibold tracking-tight">99.2%</div>
            <div className="text-sm text-gray-400 mt-1">Citation Accuracy</div>
          </div>
        </div>

        {/* Gliding line */}
        <div className="absolute bottom-0 left-0 right-0 h-px bg-gradient-to-r from-transparent via-white/30 to-transparent animate-[glide_3s_ease-in-out_infinite]" />
      </section>

      {/* FEATURES SECTION */}
      <section id="features" className="py-32 px-[5%]">
        <div className="text-center max-w-[700px] mx-auto mb-20 reveal opacity-0 translate-y-10 transition-all duration-700 [&.visible]:opacity-100 [&.visible]:translate-y-0">
          <div className="text-xs uppercase tracking-[0.15em] text-gray-400 mb-4">Capabilities</div>
          <h2 className="text-4xl md:text-5xl font-semibold tracking-tight mb-4">What You Can Do</h2>
          <p className="text-lg text-gray-400 leading-relaxed">
            Purpose-built tools for legal professionals. No generic AI, no hallucinations, just accurate legal intelligence.
          </p>
        </div>

        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6 max-w-[1200px] mx-auto">
          {[
            {
              num: "01",
              title: "Legal Research",
              desc: "Search across Supreme Court, High Courts, and Tribunals. Get relevant precedents with proper citations and ratio decidendi extraction.",
            },
            {
              num: "02",
              title: "Document Drafting",
              desc: "Generate legal notices, bail applications, and pleadings. Court-specific formatting with proper legal language and structure.",
            },
            {
              num: "03",
              title: "Property Analysis",
              desc: "Upload property documents for title verification. Automated chain analysis, encumbrance detection, and risk assessment.",
            },
            {
              num: "04",
              title: "Case Analysis",
              desc: "Break down complex judgments into digestible summaries. Identify key holdings, distinguish precedents, and understand implications.",
            },
            {
              num: "05",
              title: "Legal Consultation",
              desc: "AI-assisted case assessment for client queries. Structured analysis with relevant provisions and case law references.",
            },
            {
              num: "06",
              title: "Document OCR",
              desc: "Extract text from scanned legal documents and court orders. Handles handwritten notes, stamps, and degraded paper quality.",
            },
          ].map((feature, i) => (
            <div
              key={feature.num}
              className="reveal opacity-0 translate-y-10 transition-all duration-700 [&.visible]:opacity-100 [&.visible]:translate-y-0 bg-gradient-to-b from-[#111] to-[#0a0a0a] border border-white/5 rounded-2xl p-8 hover:-translate-y-1 hover:border-white/10 hover:bg-gradient-to-b hover:from-[#1a1a1a] hover:to-[#111] group"
              style={{ transitionDelay: `${i * 100}ms` }}
            >
              <div className="text-xs text-gray-500 tracking-wider mb-4">{feature.num}</div>
              <h3 className="text-xl font-semibold mb-3 tracking-tight">{feature.title}</h3>
              <p className="text-sm text-gray-400 leading-relaxed">{feature.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* HOW IT WORKS */}
      <section id="how-it-works" className="py-32 px-[5%] bg-[#0a0a0a]">
        <div className="text-center max-w-[700px] mx-auto mb-20 reveal opacity-0 translate-y-10 transition-all duration-700 [&.visible]:opacity-100 [&.visible]:translate-y-0">
          <div className="text-xs uppercase tracking-[0.15em] text-gray-400 mb-4">Process</div>
          <h2 className="text-4xl md:text-5xl font-semibold tracking-tight mb-4">How It Works</h2>
          <p className="text-lg text-gray-400 leading-relaxed">
            Simple workflow, powerful results. Get started in minutes.
          </p>
        </div>

        <div className="max-w-[900px] mx-auto">
          {[
            {
              num: "01",
              title: "Input Your Query",
              desc: "Describe your legal question in plain language or upload relevant documents. Our system understands legal context and terminology automatically.",
            },
            {
              num: "02",
              title: "AI Processing",
              desc: "Multiple specialized models analyze your request. Legal research, document parsing, and case law matching happen simultaneously for comprehensive results.",
            },
            {
              num: "03",
              title: "Verified Output",
              desc: "Receive structured responses with proper citations, relevant case laws, and applicable provisions. Every reference is verifiable and traceable.",
            },
          ].map((step, i) => (
            <div
              key={step.num}
              className="reveal opacity-0 translate-y-10 transition-all duration-700 [&.visible]:opacity-100 [&.visible]:translate-y-0 flex flex-col md:flex-row gap-8 py-10 border-b border-white/5 last:border-0"
              style={{ transitionDelay: `${i * 150}ms` }}
            >
              <div className="text-6xl font-semibold text-[#2a2a2a] leading-none min-w-[80px]">
                {step.num}
              </div>
              <div>
                <h3 className="text-2xl font-semibold mb-2 tracking-tight">{step.title}</h3>
                <p className="text-gray-400 leading-relaxed max-w-[500px]">{step.desc}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* USE CASES */}
      <section id="use-cases" className="py-32 px-[5%]">
        <div className="text-center max-w-[700px] mx-auto mb-20 reveal opacity-0 translate-y-10 transition-all duration-700 [&.visible]:opacity-100 [&.visible]:translate-y-0">
          <div className="text-xs uppercase tracking-[0.15em] text-gray-400 mb-4">Applications</div>
          <h2 className="text-4xl md:text-5xl font-semibold tracking-tight mb-4">Built For</h2>
          <p className="text-lg text-gray-400 leading-relaxed">
            Whether you&apos;re a solo practitioner or part of a large firm, LegalIndia.AI adapts to your workflow.
          </p>
        </div>

        <div className="grid md:grid-cols-2 gap-4 max-w-[1000px] mx-auto">
          {[
            {
              title: "Litigation Lawyers",
              desc: "Research precedents, prepare arguments, and draft court submissions faster. Never miss a relevant judgment again.",
            },
            {
              title: "Corporate Legal Teams",
              desc: "Contract analysis, regulatory compliance research, and due diligence support. Scale your legal operations efficiently.",
            },
            {
              title: "Real Estate Lawyers",
              desc: "Property title verification, document analysis, and transaction risk assessment. Comprehensive property intelligence.",
            },
            {
              title: "Law Students",
              desc: "Research assistance for moot courts, internships, and academic work. Learn from structured legal analysis.",
            },
          ].map((useCase, i) => (
            <div
              key={useCase.title}
              className="reveal opacity-0 translate-y-10 transition-all duration-700 [&.visible]:opacity-100 [&.visible]:translate-y-0 bg-[#111] border border-white/5 rounded-xl p-6 hover:border-white/10 hover:bg-[#1a1a1a] transition-all"
              style={{ transitionDelay: `${i * 100}ms` }}
            >
              <h3 className="text-lg font-semibold mb-2">{useCase.title}</h3>
              <p className="text-sm text-gray-400 leading-relaxed">{useCase.desc}</p>
            </div>
          ))}
        </div>
      </section>

      {/* CTA SECTION */}
      <section className="py-36 px-[5%] text-center relative">
        <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[600px] h-[600px] bg-[radial-gradient(circle,rgba(255,255,255,0.02)_0%,transparent_70%)] pointer-events-none" />

        <h2 className="reveal opacity-0 translate-y-10 transition-all duration-700 [&.visible]:opacity-100 [&.visible]:translate-y-0 text-4xl md:text-6xl font-semibold tracking-tight mb-6">
          Ready to Transform
          <br />
          Your Legal Practice?
        </h2>
        <p className="reveal opacity-0 translate-y-10 transition-all duration-700 [&.visible]:opacity-100 [&.visible]:translate-y-0 text-xl text-gray-400 mb-10 max-w-[500px] mx-auto [transition-delay:100ms]">
          Join thousands of legal professionals already using LegalIndia.AI.
        </p>
        <div className="reveal opacity-0 translate-y-10 transition-all duration-700 [&.visible]:opacity-100 [&.visible]:translate-y-0 flex flex-col sm:flex-row gap-4 justify-center [transition-delay:200ms]">
          <a
            href="#features"
            className="w-48 h-14 flex items-center justify-center text-base font-medium bg-white text-black rounded-md hover:bg-gray-300 transition-all hover:-translate-y-0.5 hover:shadow-[0_4px_20px_rgba(255,255,255,0.15)]"
          >
            Get Started Free
          </a>
          <Link
            href="/login"
            className="w-48 h-14 flex items-center justify-center text-base font-medium bg-neutral-800 text-white rounded-md hover:bg-neutral-700 transition-all hover:-translate-y-0.5 hover:shadow-[0_4px_20px_rgba(255,255,255,0.1)]"
          >
            Login
          </Link>
        </div>
      </section>

      {/* FOOTER */}
      <footer className="bg-[#0a0a0a] border-t border-white/5 py-16 px-[5%]">
        <div className="max-w-[1200px] mx-auto flex flex-col md:flex-row justify-between items-start gap-12">
          <div className="max-w-[300px]">
            <div className="text-xl font-semibold mb-4">
              LegalIndia<span className="text-gray-400 font-normal">.AI</span>
            </div>
            <p className="text-sm text-gray-400 leading-relaxed">
              AI-powered legal intelligence for Indian law professionals. Research, draft, and analyze with confidence.
            </p>
          </div>

          <div className="flex flex-wrap gap-16">
            <div>
              <h4 className="text-xs uppercase tracking-wider text-gray-400 mb-4">Product</h4>
              <ul className="space-y-3">
                <li><a href="#features" className="text-sm text-gray-500 hover:text-white transition-colors">Features</a></li>
                <li><a href="#use-cases" className="text-sm text-gray-500 hover:text-white transition-colors">Use Cases</a></li>
                <li><a href="#" className="text-sm text-gray-500 hover:text-white transition-colors">Pricing</a></li>
              </ul>
            </div>
            <div>
              <h4 className="text-xs uppercase tracking-wider text-gray-400 mb-4">Resources</h4>
              <ul className="space-y-3">
                <li><a href="#" className="text-sm text-gray-500 hover:text-white transition-colors">Documentation</a></li>
                <li><a href="#" className="text-sm text-gray-500 hover:text-white transition-colors">Support</a></li>
              </ul>
            </div>
            <div>
              <h4 className="text-xs uppercase tracking-wider text-gray-400 mb-4">Company</h4>
              <ul className="space-y-3">
                <li><a href="#" className="text-sm text-gray-500 hover:text-white transition-colors">About</a></li>
                <li><a href="#" className="text-sm text-gray-500 hover:text-white transition-colors">Contact</a></li>
              </ul>
            </div>
          </div>
        </div>

        <div className="max-w-[1200px] mx-auto mt-12 pt-8 border-t border-white/5 flex flex-col md:flex-row justify-between items-center gap-4">
          <p className="text-sm text-gray-500">&copy; 2025 LegalIndia.AI. All rights reserved.</p>
          <div className="flex gap-8">
            <a href="#" className="text-sm text-gray-500 hover:text-white transition-colors">Privacy Policy</a>
            <a href="#" className="text-sm text-gray-500 hover:text-white transition-colors">Terms of Service</a>
          </div>
        </div>
      </footer>

      <style jsx>{`
        @keyframes glide {
          0% { transform: translateX(-100%); }
          100% { transform: translateX(100%); }
        }
      `}</style>
    </div>
  );
}

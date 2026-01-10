"use client";

import { motion } from "framer-motion";
import { useEffect, useState } from "react";

interface IntroAnimationProps {
  onComplete: () => void;
}

export default function IntroAnimation({ onComplete }: IntroAnimationProps) {
  const [phase, setPhase] = useState<"logo" | "text" | "exit">("logo");

  useEffect(() => {
    const timer1 = setTimeout(() => setPhase("text"), 1000);
    const timer2 = setTimeout(() => setPhase("exit"), 2500);
    const timer3 = setTimeout(() => onComplete(), 3000);

    return () => {
      clearTimeout(timer1);
      clearTimeout(timer2);
      clearTimeout(timer3);
    };
  }, [onComplete]);

  return (
    <motion.div
      className="fixed inset-0 z-[100] bg-black flex flex-col items-center justify-center"
      initial={{ opacity: 1 }}
      animate={{ opacity: phase === "exit" ? 0 : 1 }}
      transition={{ duration: 0.5 }}
    >
      {/* Logo */}
      <motion.div
        className="text-4xl md:text-6xl font-semibold tracking-tight"
        initial={{ opacity: 0, y: 20 }}
        animate={{
          opacity: phase === "logo" || phase === "text" ? 1 : 0,
          y: 0
        }}
        transition={{ duration: 0.6, ease: "easeOut" }}
      >
        LegalIndia<span className="text-gray-400 font-normal">.AI</span>
      </motion.div>

      {/* Tagline */}
      <motion.p
        className="text-lg md:text-xl text-gray-400 mt-4"
        initial={{ opacity: 0, y: 10 }}
        animate={{
          opacity: phase === "text" ? 1 : 0,
          y: phase === "text" ? 0 : 10
        }}
        transition={{ duration: 0.5, ease: "easeOut" }}
      >
        Legal Research. Redefined.
      </motion.p>

      {/* Loading bar */}
      <motion.div
        className="absolute bottom-20 w-48 h-0.5 bg-white/10 rounded-full overflow-hidden"
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ delay: 0.3 }}
      >
        <motion.div
          className="h-full bg-white/50"
          initial={{ width: "0%" }}
          animate={{ width: "100%" }}
          transition={{ duration: 2.5, ease: "easeInOut" }}
        />
      </motion.div>
    </motion.div>
  );
}

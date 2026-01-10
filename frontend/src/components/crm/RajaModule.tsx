/**
 * Raja Module - Coming Soon
 */

"use client";

import { Crown } from "lucide-react";

export default function RajaModule() {
  return (
    <div className="h-full flex flex-col items-center justify-center p-6">
      <div className="text-center space-y-4">
        <div className="w-16 h-16 mx-auto rounded-full bg-amber-100 dark:bg-amber-900/30 flex items-center justify-center">
          <Crown className="w-8 h-8 text-amber-600 dark:text-amber-400" />
        </div>
        <h2 className="text-2xl font-semibold text-neutral-800 dark:text-neutral-200">
          Raja
        </h2>
        <p className="text-neutral-500 dark:text-neutral-400 max-w-md">
          Coming soon. This module is under development.
        </p>
      </div>
    </div>
  );
}

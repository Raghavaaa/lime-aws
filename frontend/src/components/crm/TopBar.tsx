/**
 * Top Bar - Brand + Tool Navigation + User menu
 * Navigation: Opinion, Research, Case Discussion
 */

"use client";

import { useRouter } from "next/navigation";
import Link from "next/link";
import Image from "next/image";
import { useClerk, useUser } from "@clerk/nextjs";
import { useCRM } from "@/contexts/CRMContext";
import { useTheme } from "@/contexts/ThemeContext";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
// Note: DropdownMenu is still used for user profile menu
import { clearAuth } from "@/lib/auth";

export default function TopBar() {
  const { activeTool, setActiveTool, user } = useCRM();
  const { resolvedTheme, setTheme } = useTheme();
  const { signOut } = useClerk();
  const { user: clerkUser } = useUser();
  const router = useRouter();

  const handleLogout = async () => {
    clearAuth();
    await signOut();
    router.push("/login");
  };

  const displayName = clerkUser?.fullName || clerkUser?.firstName || user?.full_name || "Account";

  return (
    <header className="h-14 bg-white/95 dark:bg-black/95 backdrop-blur-xl border-b border-neutral-200/20 dark:border-neutral-800/20 transition-all duration-300">
      <div className="h-full flex items-center justify-between px-6">
        {/* Brand with Logo */}
        <Link href="/crm" className="flex items-center gap-2.5">
          <Image
            src="/logo0.png"
            alt="LegalIndia.ai"
            width={560}
            height={144}
            className="h-36 w-auto dark:hidden"
            priority
          />
          <Image
            src="/logo1.png"
            alt="LegalIndia.ai"
            width={560}
            height={144}
            className="h-36 w-auto hidden dark:block"
            priority
          />
        </Link>

        {/* Tool Navigation - 3 Modules Only */}
        <nav className="flex items-center gap-1">
          <Button
            variant={activeTool === "property_opinion" ? "default" : "ghost"}
            size="sm"
            onClick={() => setActiveTool("property_opinion")}
            className={`h-9 px-4 ${
              activeTool === "property_opinion"
                ? "bg-neutral-800 dark:bg-neutral-700 text-white"
                : "text-neutral-600 dark:text-neutral-400 hover:text-neutral-900 dark:hover:text-white hover:bg-neutral-100 dark:hover:bg-neutral-800"
            }`}
          >
            <span className="font-medium">Opinion</span>
          </Button>
          <Button
            variant={activeTool === "factual_research" ? "default" : "ghost"}
            size="sm"
            onClick={() => setActiveTool("factual_research")}
            className={`h-9 px-4 ${
              activeTool === "factual_research"
                ? "bg-neutral-800 dark:bg-neutral-700 text-white"
                : "text-neutral-600 dark:text-neutral-400 hover:text-neutral-900 dark:hover:text-white hover:bg-neutral-100 dark:hover:bg-neutral-800"
            }`}
          >
            <span className="font-medium">Research</span>
          </Button>
          <Button
            variant={activeTool === "case_discussion" ? "default" : "ghost"}
            size="sm"
            onClick={() => setActiveTool("case_discussion")}
            className={`h-9 px-4 ${
              activeTool === "case_discussion"
                ? "bg-neutral-800 dark:bg-neutral-700 text-white"
                : "text-neutral-600 dark:text-neutral-400 hover:text-neutral-900 dark:hover:text-white hover:bg-neutral-100 dark:hover:bg-neutral-800"
            }`}
          >
            <span className="font-medium">Case Discussion</span>
          </Button>
        </nav>

        {/* Right side */}
        <div className="flex items-center gap-3">
          <button
            onClick={() => setTheme(resolvedTheme === "dark" ? "light" : "dark")}
            className="text-xs text-neutral-500 dark:text-neutral-400 hover:text-neutral-900 dark:hover:text-white transition-colors px-2 py-1"
          >
            {resolvedTheme === "dark" ? "Light" : "Dark"}
          </button>

          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                variant="ghost"
                size="sm"
                className="gap-2 text-neutral-700 dark:text-neutral-300 hover:text-neutral-900 dark:hover:text-white hover:bg-neutral-100 dark:hover:bg-neutral-800"
              >
                <div className="w-7 h-7 rounded-full bg-neutral-200 dark:bg-neutral-700 flex items-center justify-center overflow-hidden">
                  {clerkUser?.imageUrl ? (
                    <Image
                      src={clerkUser.imageUrl}
                      alt={displayName}
                      width={28}
                      height={28}
                      className="w-7 h-7 rounded-full"
                    />
                  ) : (
                    <span className="text-xs font-medium text-neutral-600 dark:text-neutral-300">
                      {displayName.charAt(0).toUpperCase()}
                    </span>
                  )}
                </div>
                <span className="hidden md:inline text-sm font-medium">
                  {displayName}
                </span>
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-44 bg-white dark:bg-neutral-900 border-neutral-200 dark:border-neutral-800">
              <DropdownMenuItem asChild>
                <Link href="/crm/settings" className="text-sm text-neutral-700 dark:text-neutral-200 hover:text-neutral-900 dark:hover:text-white">Settings</Link>
              </DropdownMenuItem>
              <DropdownMenuSeparator className="bg-neutral-200 dark:bg-neutral-800" />
              <DropdownMenuItem onClick={handleLogout} className="text-neutral-600 dark:text-neutral-400 hover:text-neutral-900 dark:hover:text-white text-sm">
                Logout
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </div>
    </header>
  );
}

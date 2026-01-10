/**
 * B) Global Layout & Navigation
 * CRM Layout - Three-panel shell wrapper
 */

"use client";

import { ReactNode } from "react";
import { CRMProvider } from "@/contexts/CRMContext";

export default function CRMLayout({
  children,
}: {
  children: ReactNode;
}) {
  return <CRMProvider>{children}</CRMProvider>;
}

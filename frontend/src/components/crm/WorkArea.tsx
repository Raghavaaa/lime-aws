/**
 * Work Area - Shows active module
 * 3 Modules: Opinion, Research, Case Discussion
 * All modules stay mounted for uninterrupted navigation
 */

"use client";

import { useCRM } from "@/contexts/CRMContext";
import PropertyOpinionModule from "@/components/crm/PropertyOpinionModule";
import CaseDiscussionModule from "@/components/crm/CaseDiscussionModule";
import FactualLegalResearchModule from "@/components/crm/FactualLegalResearchModule";

export default function WorkArea() {
  const { activeTool } = useCRM();

  return (
    <main className="flex-1 overflow-hidden bg-white/50 dark:bg-black/50 backdrop-blur-sm transition-colors duration-300 relative">
      {/* All modules stay mounted - hidden with CSS for uninterrupted processes */}
      <div className={`absolute inset-0 ${activeTool === "property_opinion" ? "visible z-10" : "invisible z-0"}`}>
        <div className="h-full overflow-y-auto p-6">
          <PropertyOpinionModule />
        </div>
      </div>

      <div className={`absolute inset-0 ${activeTool === "factual_research" ? "visible z-10" : "invisible z-0"}`}>
        <FactualLegalResearchModule />
      </div>

      <div className={`absolute inset-0 ${activeTool === "case_discussion" ? "visible z-10" : "invisible z-0"}`}>
        <CaseDiscussionModule />
      </div>

      {activeTool === "none" && (
        <div className="flex items-center justify-center h-full">
          <p className="text-neutral-400 dark:text-neutral-500">Select a tool to get started</p>
        </div>
      )}
    </main>
  );
}

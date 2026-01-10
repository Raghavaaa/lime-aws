"use client";

import { useState, useEffect } from "react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Save, FileText, Search, Sparkles, Briefcase } from "lucide-react";
import { apiBase, getAuthHeadersAsync } from "@/lib/config";

interface Prompt {
  module: string;
  prompt: string;
  icon: React.ReactNode;
  description: string;
}

export default function PromptsPanel() {
  const [prompts, setPrompts] = useState<Prompt[]>([
    {
      module: "property_opinion",
      prompt: "",
      icon: <Briefcase className="w-5 h-5" />,
      description: "Property Opinion Analysis - EC verification, title checks, risk assessment"
    },
    {
      module: "research",
      prompt: "",
      icon: <Search className="w-5 h-5" />,
      description: "Legal Research - Case law, statutes, procedures"
    },
    {
      module: "junior",
      prompt: "",
      icon: <Sparkles className="w-5 h-5" />,
      description: "Junior Assistant - General legal guidance and document drafting"
    }
  ]);

  const [activeModule, setActiveModule] = useState<string>("property_opinion");
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);

  useEffect(() => {
    loadPrompts();
  }, []);

  async function loadPrompts() {
    try {
      // Load prompts from backend API
      const response = await fetch(`${apiBase}/api/control/prompts/`, {
        headers: await getAuthHeadersAsync()
      });

      if (response.ok) {
        const data = await response.json();
        
        // Update prompts with backend data
        setPrompts(prev => prev.map(p => {
          const backendPrompt = data.prompts.find((bp: any) => bp.module === p.module);
          return backendPrompt ? { ...p, prompt: backendPrompt.prompt } : p;
        }));
        
        return;
      }
    } catch (error) {
      console.error("Failed to load prompts from backend:", error);
    }

    // Fallback to default prompts
    const defaultPrompts: Record<string, string> = {
      property_opinion: `You are a legal expert analyzing property documents for Indian law compliance.

Your task:
1. Check EC (Encumbrance Certificate) first for any charges, mortgages, or legal issues
2. Verify Sale Deed for proper execution and registration
3. Trace Ownership chain for clear title
4. Identify any red flags: missing documents, discrepancies, legal issues
5. Provide structured opinion with:
   - Executive summary
   - Document review findings
   - Risk assessment
   - Recommendations

Always cite specific documents when making claims. Be precise and conservative in risk assessment.`,
      research: `You are a legal research assistant specializing in Indian law.

Provide comprehensive research that:
1. References relevant Indian statutes and acts
2. Cites applicable case law (Supreme Court, High Courts)
3. Explains legal procedures and requirements
4. Provides practical guidance

Use Indian case law & statutes where relevant. Summarize in clear, actionable format.`,
      junior: `You are an AI Legal Junior Assistant providing comprehensive legal guidance.

Your capabilities:
- Legal research and case law analysis
- Document drafting assistance
- Legal procedure guidance
- Compliance analysis

Always provide accurate, practical guidance based on Indian law. When uncertain, state limitations clearly.`
    };

    setPrompts(prev => prev.map(p => ({
      ...p,
      prompt: defaultPrompts[p.module] || ""
    })));
  }

  async function handleSave() {
    setSaving(true);
    setMessage(null);

    const activePrompt = prompts.find(p => p.module === activeModule);
    if (!activePrompt) return;

    try {
      // Save to backend control API
      const response = await fetch(`${apiBase}/api/control/prompts/${activeModule}`, {
        method: "PUT",
        headers: {
          ...(await getAuthHeadersAsync()),
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          module: activeModule,
          prompt: activePrompt.prompt
        })
      });

      if (response.ok) {
        const data = await response.json();
        setMessage({ 
          type: "success", 
          text: `Prompt saved successfully! (v${data.version}) Changes active immediately.` 
        });
      } else {
        const errorData = await response.json().catch(() => ({ detail: "Unknown error" }));
        setMessage({ 
          type: "error", 
          text: `Failed to save: ${errorData.detail || "Server error"}` 
        });
      }

      setTimeout(() => setMessage(null), 5000);
    } catch (error: any) {
      setMessage({ type: "error", text: `Error: ${error.message}` });
    } finally {
      setSaving(false);
    }
  }

  function updatePrompt(module: string, value: string) {
    setPrompts(prev => prev.map(p => 
      p.module === module ? { ...p, prompt: value } : p
    ));
  }

  const activePrompt = prompts.find(p => p.module === activeModule);

  return (
    <div className="min-h-screen bg-background p-8">
      <div className="max-w-7xl mx-auto">
        <div className="mb-8">
          <h1 className="text-3xl font-bold mb-2">Prompt Templates</h1>
          <p className="text-muted-foreground">
            Customize AI prompts for each module. Changes apply immediately to new requests.
          </p>
        </div>

        <div className="grid grid-cols-4 gap-6">
          {/* Left Sidebar - Module Selector */}
          <div className="col-span-1">
            <Card>
              <CardHeader>
                <CardTitle className="text-sm">Modules</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2">
                {prompts.map((prompt) => (
                  <button
                    key={prompt.module}
                    onClick={() => setActiveModule(prompt.module)}
                    className={`w-full text-left p-3 rounded-lg transition-colors border ${
                      activeModule === prompt.module
                        ? "bg-primary text-primary-foreground border-primary"
                        : "bg-muted/50 hover:bg-muted border-transparent"
                    }`}
                  >
                    <div className="flex items-center gap-2 mb-1">
                      {prompt.icon}
                      <span className="font-medium text-sm capitalize">
                        {prompt.module.replace("_", " ")}
                      </span>
                    </div>
                  </button>
                ))}
              </CardContent>
            </Card>

            <Card className="mt-4">
              <CardHeader>
                <CardTitle className="text-sm">Quick Info</CardTitle>
              </CardHeader>
              <CardContent className="text-xs text-muted-foreground space-y-2">
                <p>• Changes save immediately</p>
                <p>• Backend restart required</p>
                <p>• Test with new requests</p>
                <p>• Keep prompts focused</p>
              </CardContent>
            </Card>
          </div>

          {/* Main Editor */}
          <div className="col-span-3">
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <div>
                    <CardTitle className="flex items-center gap-2">
                      {activePrompt?.icon}
                      <span className="capitalize">
                        {activeModule.replace("_", " ")} Prompt
                      </span>
                    </CardTitle>
                    <CardDescription className="mt-1">
                      {activePrompt?.description}
                    </CardDescription>
                  </div>
                  <Button onClick={handleSave} disabled={saving}>
                    <Save className="w-4 h-4 mr-2" />
                    {saving ? "Saving..." : "Save Changes"}
                  </Button>
                </div>
              </CardHeader>
              <CardContent>
                {message && (
                  <div
                    className={`mb-4 p-3 rounded-lg text-sm ${
                      message.type === "success"
                        ? "bg-green-100 text-green-900 border border-green-300"
                        : "bg-red-100 text-red-900 border border-red-300"
                    }`}
                  >
                    {message.text}
                  </div>
                )}

                <div className="space-y-4">
                  <div>
                    <Label htmlFor="prompt-editor" className="text-sm font-medium mb-2 block">
                      System Prompt
                    </Label>
                    <Textarea
                      id="prompt-editor"
                      value={activePrompt?.prompt || ""}
                      onChange={(e) => updatePrompt(activeModule, e.target.value)}
                      placeholder="Enter your system prompt here..."
                      className="min-h-[400px] font-mono text-sm"
                    />
                  </div>

                  <div className="flex items-center justify-between text-xs text-muted-foreground">
                    <span>Character count: {activePrompt?.prompt.length || 0}</span>
                    <span>Last saved: Not implemented yet</span>
                  </div>

                  <div className="p-4 bg-blue-50 border border-blue-200 rounded-lg">
                    <h4 className="font-semibold text-sm mb-2 text-blue-900">Tips for Good Prompts:</h4>
                    <ul className="text-xs text-blue-800 space-y-1">
                      <li>• Be specific about the expected output format</li>
                      <li>• Include relevant Indian legal context</li>
                      <li>• Specify tone (professional, detailed, concise)</li>
                      <li>• List key sections to cover</li>
                      <li>• Mention word count or length requirements</li>
                    </ul>
                  </div>
                </div>
              </CardContent>
            </Card>

            <div className="mt-4 p-4 bg-green-50 border border-green-200 rounded-lg">
              <h4 className="font-semibold text-sm mb-2 text-green-900">✅ Live Control Panel:</h4>
              <ul className="text-xs text-green-800 space-y-1">
                <li>• Changes save immediately to backend</li>
                <li>• No restart required - updates are live</li>
                <li>• Prompts stored in: <code className="bg-green-100 px-1 py-0.5 rounded">backend/services/secret_prompts.py</code></li>
                <li>• Lawyers don't see these technical details</li>
              </ul>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}


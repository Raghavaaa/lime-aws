/**
 * Profile Page - View and edit user profile
 */

"use client";

import { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { apiBase, getAuthHeadersAsync } from "@/lib/config";
import { getCurrentUser, getAuthToken } from "@/lib/auth";
import { ArrowLeft, Save, Loader2 } from "lucide-react";
import Link from "next/link";

export default function ProfilePage() {
  const router = useRouter();
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);
  
  const [formData, setFormData] = useState({
    email: "",
    full_name: "",
    phone: "",
    bar_council_number: "",
    law_firm: "",
  });

  useEffect(() => {
    loadProfile();
  }, []);

  async function loadProfile() {
    try {
      setIsLoading(true);
      setError(null);
      
      // Check token first
      const token = getAuthToken();
      if (!token) {
        router.push("/login");
        return;
      }

      const response = await fetch(`${apiBase}/api/crm/me`, {
        headers: await getAuthHeadersAsync(),
      });

      if (!response.ok) {
        if (response.status === 401) {
          router.push("/login");
          return;
        }
        throw new Error(`Failed to load profile: ${response.status}`);
      }

      const data = await response.json();
      setFormData({
        email: data.email || "",
        full_name: data.full_name || "",
        phone: data.phone || "",
        bar_council_number: data.bar_council_number || "",
        law_firm: data.law_firm || "",
      });
    } catch (err: any) {
      setError(err.message || "Failed to load profile");
    } finally {
      setIsLoading(false);
    }
  }

  async function handleSave() {
    try {
      setIsSaving(true);
      setError(null);
      setSuccess(false);

      const response = await fetch(`${apiBase}/api/crm/update_profile`, {
        method: "POST",
        headers: await getAuthHeadersAsync(),
        body: JSON.stringify({
          full_name: formData.full_name,
          phone: formData.phone,
          bar_council_number: formData.bar_council_number,
          law_firm: formData.law_firm,
        }),
      });

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({ detail: "Failed to update profile" }));
        throw new Error(errorData.detail || `Update failed: ${response.status}`);
      }

      setSuccess(true);
      setTimeout(() => setSuccess(false), 3000);
      
      // Reload profile to get latest data
      await loadProfile();
    } catch (err: any) {
      setError(err.message || "Failed to update profile");
    } finally{
      setIsSaving(false);
    }
  }

  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-screen">
        <Loader2 className="w-8 h-8 animate-spin text-muted-foreground" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gradient-to-b from-background via-background to-muted/20">
      <div className="max-w-2xl mx-auto p-6">
        <div className="mb-6">
          <Link href="/crm" className="inline-flex items-center gap-2 text-muted-foreground hover:text-foreground">
            <ArrowLeft className="w-4 h-4" />
            Back to CRM
          </Link>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>Profile</CardTitle>
            <CardDescription>Manage your account information</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {error && (
              <div className="p-3 bg-neutral-100 text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300 rounded-md text-sm">
                {error}
              </div>
            )}
            
            {success && (
              <div className="p-3 bg-neutral-100 text-neutral-700 dark:bg-neutral-800 dark:text-neutral-300 rounded-md text-sm">
                Profile updated successfully!
              </div>
            )}

            <div className="space-y-2">
              <Label htmlFor="email">Email</Label>
              <Input
                id="email"
                type="email"
                value={formData.email}
                disabled
                className="bg-muted"
              />
              <p className="text-xs text-muted-foreground">Email cannot be changed</p>
            </div>

            <div className="space-y-2">
              <Label htmlFor="full_name">Full Name *</Label>
              <Input
                id="full_name"
                value={formData.full_name}
                onChange={(e) => setFormData({ ...formData, full_name: e.target.value })}
                placeholder="Your full name"
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="phone">Phone *</Label>
              <Input
                id="phone"
                value={formData.phone}
                onChange={(e) => setFormData({ ...formData, phone: e.target.value })}
                placeholder="+91 98765 43210"
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="bar_council_number">Bar Council Number</Label>
              <Input
                id="bar_council_number"
                value={formData.bar_council_number}
                onChange={(e) => setFormData({ ...formData, bar_council_number: e.target.value })}
                placeholder="Optional"
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="law_firm">Law Firm</Label>
              <Input
                id="law_firm"
                value={formData.law_firm}
                onChange={(e) => setFormData({ ...formData, law_firm: e.target.value })}
                placeholder="Optional"
              />
            </div>

            <div className="flex gap-2 pt-4">
              <Button
                onClick={handleSave}
                disabled={isSaving || !formData.full_name || !formData.phone}
                className="gap-2"
              >
                {isSaving ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    Saving...
                  </>
                ) : (
                  <>
                    <Save className="w-4 h-4" />
                    Save Changes
                  </>
                )}
              </Button>
              <Button variant="outline" onClick={() => router.back()}>
                Cancel
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}



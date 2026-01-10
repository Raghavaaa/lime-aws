/**
 * Auth utilities - Clerk compatibility layer
 * These functions provide backwards compatibility with old auth code
 */

// Get auth token from Clerk (for API calls)
export function getAuthToken(): string | null {
  // In client components, use useAuth() hook instead
  // This is for backwards compatibility
  if (typeof window === 'undefined') return null;

  // Clerk stores the session token, but we access it via the hook
  // For API calls, use getToken() from useAuth()
  return null;
}

// Set auth token - no longer needed with Clerk
export function setAuthToken(token: string, user?: any): void {
  // Clerk handles token storage automatically
  console.warn('setAuthToken is deprecated with Clerk auth');
}

// Clear auth - use Clerk's signOut
export function clearAuth(): void {
  // Clerk handles sign out via useClerk().signOut()
  if (typeof window !== 'undefined') {
    // Clear any legacy storage
    localStorage.removeItem('auth_token');
    localStorage.removeItem('token');
    localStorage.removeItem('user');
    localStorage.removeItem('legalindia_user');
  }
}

// Get current user from localStorage cache
export function getCurrentUser(): {
  id?: string;
  email?: string;
  full_name?: string;
  phone?: string;
  profile_complete?: boolean;
} | null {
  if (typeof window === 'undefined') return null;

  try {
    const cached = localStorage.getItem('user');
    if (cached) {
      return JSON.parse(cached);
    }
  } catch (e) {
    // Ignore parse errors
  }
  return null;
}

// Check if profile is complete
export function isProfileComplete(): boolean {
  const user = getCurrentUser();
  return user?.profile_complete ?? false;
}

// Save user to localStorage (for caching)
export function saveUser(user: any): void {
  if (typeof window !== 'undefined' && user) {
    localStorage.setItem('user', JSON.stringify(user));
    // Also save as legalindia_user for history storage compatibility
    localStorage.setItem('legalindia_user', JSON.stringify({
      ...user,
      lawyer_id: user.id,
    }));
  }
}

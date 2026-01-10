# LegalIndia Frontend

Complete frontend implementation following A-K requirements.

## Setup

```bash
cd legalindia/frontend
npm install
npm run dev
```

## Structure

- `src/app/` - Next.js pages (login, CRM)
- `src/components/ui/` - Base UI components
- `src/components/crm/` - CRM-specific components
- `src/contexts/` - React context (CRM state)
- `src/lib/` - Utilities (auth, config, utils)

## Features

### A) Authentication & Profile Gate
- OAuth Google + Email-OTP alternative
- Profile completion gate (Full Name + Phone required)
- Blocks CRM access until `profile_complete=true`

### B) Three-Panel CRM Shell
- Left: Clients section
- Top: Brand + 4 actions + Storage + User menu
- Center: Work area
- Right: History pane

### C) Clients Pane
- Add Client (Name required, Email/Phone optional)
- Search and scrollable list
- Selecting client sets `ActiveScope=client:<id>`

### D) Property Opinion
- Client-bound, upload zone, OCR, Draft, Rectify, PDF export

### E) Research
- General scope, prompt window, Save as Snippet

### F) Case
- Client-bound, Documents + Prompt tabs

### G) Junior
- Global omniprompt with command parsing

### H) History
- Scope toggle, restore state

### I) Storage Meter
- Top bar display, quota enforcement

### J) Security
- Tenant tokens, no binary to LNM, secure logout

### K) Visual Polish
- Mild gradient, no hard lines, consistent styling

## Environment Variables

Create `.env.local`:

```
NEXT_PUBLIC_API_URL=http://localhost:8006
```

## Backend Contracts

All API endpoints must:
- Validate `lawyer_id` from session
- Enforce tenant scoping server-side
- Return appropriate error codes

See backend API contracts for details.



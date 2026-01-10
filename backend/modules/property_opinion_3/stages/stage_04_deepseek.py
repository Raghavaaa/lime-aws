"""Stage 4: DeepSeek Opinion"""
import os
import re
import time
import json
import logging
from datetime import datetime
from pathlib import Path
from openai import OpenAI

logger = logging.getLogger(__name__)
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY")

PROMPT = '''You are generating a Legal Property Opinion for Indian real estate.

FORMATTING RULES:
- Use ## and ### for headers (markdown headers)
- DO NOT use ** or * for bold/italic - use <b>text</b> for bold when needed
- Use tables with | for structured data
- Use ✓ and ✗ symbols for checkmarks
- Keep output clean and professional

READ DOCUMENTS IN THIS PRIORITY:
1. Sale Deed - ROOT OF TITLE
2. EC - encumbrance check
3. Khata - municipal record
4. Tax Receipt - compliance proof
5. RTC - revenue records
6. Betterment/Development Charges
7. DC Conversion Order
8. Legal Heirship/Family Tree
9. CTS Extract
10. Allotment Letter (BDA/MUDA/KIADB/KHB)
11. Death Certificate
12. Release/Settlement/Partition Deed
13. POA, Building Plan, Possession Certificate, NOCs

SUFFICIENCY RULE:
Sale Deed + EC (recent) + Khata + Tax Receipt = TRANSACTABLE
Development authority sites additionally need: Allotment Letter + Betterment Receipt
Inherited property needs: Death Certificate + Legal Heirship + Release Deed from all heirs

---

DOCUMENTS PROVIDED:

{context}

---

GENERATE OPINION IN THIS EXACT FORMAT:

## PROPERTY LEGAL OPINION

### 1. SCHEDULE OF PROPERTY
```
Property: [Type - Site/Plot/Apartment/House/Land]
Site/Property No: [Number]
Layout/Scheme: [Name, Stage]
Survey No: [Number]
Village: [Name]
Taluk: [Name]
District: [Name]
Measurements: [E-W × N-S] = [Area sq.ft / sq.m]

BOUNDARIES:
East: [Boundary]
West: [Boundary]
North: [Boundary]
South: [Boundary]

Registration: Doc No [X], Book [Y], Volume [Z], Year [YYYY], SRO [Name]
```

### 2. CURRENT OWNERSHIP STATUS
- Legal Owner(s): [Name(s)]
- Ownership Type: [Sole/Joint/Inherited/Undivided]
- Owner Address: [If available]
- Can Sell Now: [Yes/No/Requires co-owner consent]

If inherited:
- Original Owner: [Name] | Died: [Date]
- Legal Heirs: [Name - Share] for each heir

### 3. PERSONS INVOLVED
| Name | Relationship | Role | Appears In |
|------|--------------|------|------------|
[List ALL names from ALL documents with relationships]

### 4. DOCUMENTS FURNISHED
| Document | Date | Reference | Status |
|----------|------|-----------|--------|
[List each document with registration/certificate numbers]

### 5. DOCUMENTS NOT FURNISHED
- [ ] [Document] - [Why needed]
[List ALL missing documents required for clear title]

### 6. CHAIN OF OWNERSHIP
```
[Year] [Grantor] → [Owner] via [Document Type]
         ↓
[Continue chain to present]
```
ROOT OF TITLE: [First registered ownership document]

### 7. DOCUMENT SUMMARY
[Brief description of each document - what it proves, what gaps remain]

### 8. LEGAL COMPLIANCE
| Check | Status | Evidence |
|-------|--------|----------|
| Registered | ✓/✗ | [Details] |
| Stamp Duty | ✓/✗ | [Amount, Receipt] |
| Khata Mutation | ✓/✗ | [Number, Date] |
| Tax Current | ✓/✗ | [Year paid] |
| EC Clear | ✓/✗ | [Period covered] |
| Dev Charges | ✓/✗/NA | [If applicable] |
| Conversion | ✓/✗/NA | [If applicable] |

### 9. RISK ASSESSMENT

CRITICAL (Blocks Transaction):
- [Risk with details]

MODERATE (Needs Attention):
- [Risk with mitigation]

LOW (Acceptable):
- [Minor issues]

### 10. RECOMMENDATIONS

MANDATORY:
1. [Action required]

ADVISABLE:
1. [Verification suggested]

### 11. ADDITIONAL DATA FROM DOCUMENTS
[ALL information present in documents but not mentioned above:]
- PID/EPID numbers
- Application numbers
- Reference numbers
- Dates not mentioned
- Amounts not mentioned
- Names not in persons table
- Any other data points

---

## VERDICT: [SAFE_TO_BUY | PROCEED_WITH_CAUTION | HIGH_RISK | DO_NOT_BUY]

<b>Summary:</b> [2-3 sentences explaining verdict]

<b>Transaction Conditions:</b> [What must happen before purchase]'''


class DeepSeekStage:
    STAGE_NAME = "04_deepseek"

    def __init__(self, session_path: Path):
        self.output_dir = session_path / self.STAGE_NAME
        self.output_dir.mkdir(parents=True, exist_ok=True)
        if not DEEPSEEK_API_KEY:
            raise ValueError("DEEPSEEK_API_KEY not set")
        self.client = OpenAI(
            api_key=DEEPSEEK_API_KEY,
            base_url="https://api.deepseek.com"
        )

    async def run(self, filter_result, language="english"):
        start = time.time()
        context = filter_result.get("output", {}).get("llm_context", "")

        resp = self.client.chat.completions.create(
            model="deepseek-chat",
            messages=[{"role": "user", "content": PROMPT.format(context=context)}],
            max_tokens=4096
        )

        opinion = resp.choices[0].message.content
        verdict = re.search(
            r'VERDICT:\s*(SAFE_TO_BUY|PROCEED_WITH_CAUTION|HIGH_RISK|DO_NOT_BUY)',
            opinion
        )
        verdict = verdict.group(1) if verdict else "PROCEED_WITH_CAUTION"

        result = {
            "stage": self.STAGE_NAME,
            "created_at": datetime.now().isoformat(),
            "processing_time_seconds": round(time.time() - start, 2),
            "output": {
                "language": language,
                "opinion": opinion,
                "verdict": verdict,
                "tokens": {"total": resp.usage.total_tokens if resp.usage else 0}
            }
        }
        (self.output_dir / "stage_output.json").write_text(
            json.dumps(result, indent=2, ensure_ascii=False)
        )
        (self.output_dir / "opinion.md").write_text(opinion)
        return result

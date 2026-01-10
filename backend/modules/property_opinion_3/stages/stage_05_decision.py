"""Stage 5: Decision Handling - Approve, Reject, Add Documents"""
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


# ═══════════════════════════════════════════════════════════════════
# PROMPTS
# ═══════════════════════════════════════════════════════════════════

PROMPT_REJECT = '''You previously generated this property opinion:

--- PREVIOUS OPINION ---
{previous_opinion}
--- END PREVIOUS OPINION ---

The reviewing lawyer wants changes:

LAWYER'S INSTRUCTIONS:
{user_prompt}

---

ORIGINAL DOCUMENTS:
{context}

---

REGENERATE the opinion following the lawyer's instructions.
- Preserve accurate information from previous opinion
- Make ONLY the changes requested
- If instructions contradict document evidence, note the discrepancy
- Keep the same structured format

[Generate complete opinion in same format as before]

## VERDICT: [SAFE_TO_BUY | PROCEED_WITH_CAUTION | HIGH_RISK | DO_NOT_BUY]

Summary: [2-3 sentences]

Transaction Conditions: [What must happen before purchase]'''


PROMPT_ADD_DOCS = '''You previously generated this property opinion:

--- PREVIOUS OPINION ---
{previous_opinion}
--- END PREVIOUS OPINION ---

NEW DOCUMENTS have been added:

--- NEW DOCUMENTS ---
{new_docs_context}
--- END NEW DOCUMENTS ---

LAWYER'S NOTES:
{user_prompt}

---

COMPLETE DOCUMENT SET:
{full_context}

---

REGENERATE the opinion incorporating new documents.
- Update all sections affected by new information
- Reassess risks with new evidence
- Update "Documents Furnished" and "Documents Not Furnished"
- If new documents resolve previous risks, note explicitly
- If new documents reveal NEW risks, add them
- Recalculate verdict based on complete picture

[Generate complete opinion in same format as before]

## VERDICT: [SAFE_TO_BUY | PROCEED_WITH_CAUTION | HIGH_RISK | DO_NOT_BUY]

Summary: [2-3 sentences]

Transaction Conditions: [What must happen before purchase]'''


PROMPT_LETTERHEAD = '''Convert this approved property opinion into formal letterhead format.

APPROVED OPINION:
{opinion}

LAWYER DETAILS:
Name: {lawyer_name}
Designation: {designation}
Enrollment No: {enrollment_no}
Address: {address}
Contact: {contact}

LAWYER'S FINAL NOTES (if any):
{user_prompt}

---

Generate a FORMAL LEGAL OPINION document:

1. Remove ALL markdown (no #, *, `, tables, bullets)
2. Write in formal legal prose
3. Structure:

[LAWYER NAME]
[Designation]
Enrollment No: [X]
[Address]
[Contact]

Date: [Today's Date]
Ref: PO/[YEAR]/[NUMBER]

LEGAL OPINION
Re: Property at [Address from Schedule]

SCHEDULE OF PROPERTY
[Property details in paragraph form]

OWNERSHIP
[Current owner statement]

TITLE HISTORY
[Brief chain in prose - not arrows/diagrams]

COMPLIANCE STATUS
[Key compliance points as sentences]

OBSERVATIONS
[Any risks or conditions - as prose]

OPINION
[Final verdict in formal language]
[Transaction conditions if any]


[Signature Space]
[LAWYER NAME]
[Designation]

---

RULES:
- NO markdown formatting anywhere
- NO bullet points or numbered lists
- NO tables
- Write everything as proper legal prose
- Keep only ESSENTIAL information
- Remove Section 11 (Additional Data) completely
- This is a CLIENT DOCUMENT - professional and clean'''


# ═══════════════════════════════════════════════════════════════════
# DECISION STAGE CLASS
# ═══════════════════════════════════════════════════════════════════

class DecisionStage:
    STAGE_NAME = "05_decision"

    def __init__(self, session_path: Path):
        self.session_path = session_path
        self.output_dir = session_path / self.STAGE_NAME
        self.output_dir.mkdir(parents=True, exist_ok=True)

        if not DEEPSEEK_API_KEY:
            raise ValueError("DEEPSEEK_API_KEY not set")
        self.client = OpenAI(
            api_key=DEEPSEEK_API_KEY,
            base_url="https://api.deepseek.com"
        )

    def _call_llm(self, prompt: str) -> str:
        """Call DeepSeek LLM"""
        resp = self.client.chat.completions.create(
            model="deepseek-chat",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=4096
        )
        return resp.choices[0].message.content

    def _extract_verdict(self, opinion: str) -> str:
        """Extract verdict from opinion text"""
        match = re.search(
            r'VERDICT:\s*(SAFE_TO_BUY|PROCEED_WITH_CAUTION|HIGH_RISK|DO_NOT_BUY)',
            opinion
        )
        return match.group(1) if match else "PROCEED_WITH_CAUTION"

    def _save_iteration(self, iteration: int, opinion: str, action: str, prompt: str):
        """Save opinion iteration to disk"""
        iter_dir = self.session_path / "opinions" / f"iteration_{iteration}"
        iter_dir.mkdir(parents=True, exist_ok=True)

        (iter_dir / "opinion.md").write_text(opinion)
        (iter_dir / "meta.json").write_text(json.dumps({
            "iteration": iteration,
            "action": action,
            "user_prompt": prompt,
            "verdict": self._extract_verdict(opinion),
            "created_at": datetime.now().isoformat()
        }, indent=2))

    # ─────────────────────────────────────────────────────────────
    # APPROVE - Generate Letterhead
    # ─────────────────────────────────────────────────────────────

    async def approve(
        self,
        opinion: str,
        config: dict,
        user_prompt: str = None
    ) -> dict:
        """Generate formal letterhead from approved opinion"""
        start = time.time()

        prompt = PROMPT_LETTERHEAD.format(
            opinion=opinion,
            lawyer_name=config.get("lawyer_name", ""),
            designation=config.get("designation", "Advocate"),
            enrollment_no=config.get("enrollment_no", ""),
            address=config.get("address", ""),
            contact=config.get("contact", ""),
            user_prompt=user_prompt or "None"
        )

        letterhead_content = self._call_llm(prompt)

        # Save letterhead text
        letterhead_dir = self.output_dir / "approved"
        letterhead_dir.mkdir(parents=True, exist_ok=True)

        letterhead_txt = letterhead_dir / "letterhead.txt"
        letterhead_txt.write_text(letterhead_content)

        # Generate PDF
        pdf_path = await self._generate_pdf(letterhead_content, config, letterhead_dir)

        # Save metadata
        (letterhead_dir / "meta.json").write_text(json.dumps({
            "action": "approved",
            "config": config,
            "user_prompt": user_prompt,
            "letterhead_path": str(pdf_path),
            "created_at": datetime.now().isoformat(),
            "processing_time_seconds": round(time.time() - start, 2)
        }, indent=2))

        return {
            "letterhead_content": letterhead_content,
            "letterhead_path": str(pdf_path)
        }

    async def _generate_pdf(self, content: str, config: dict, output_dir: Path) -> Path:
        """Generate PDF from letterhead content"""
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
            from reportlab.lib.units import inch
            from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
            from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY

            pdf_path = output_dir / "Legal_Opinion.pdf"

            doc = SimpleDocTemplate(
                str(pdf_path),
                pagesize=A4,
                rightMargin=inch,
                leftMargin=inch,
                topMargin=inch,
                bottomMargin=inch
            )

            styles = getSampleStyleSheet()

            # Custom styles
            title_style = ParagraphStyle(
                'Title',
                parent=styles['Heading1'],
                fontSize=14,
                alignment=TA_CENTER,
                spaceAfter=20
            )

            body_style = ParagraphStyle(
                'Body',
                parent=styles['Normal'],
                fontSize=11,
                alignment=TA_JUSTIFY,
                spaceAfter=12,
                leading=14
            )

            header_style = ParagraphStyle(
                'Header',
                parent=styles['Normal'],
                fontSize=12,
                alignment=TA_CENTER,
                spaceAfter=6
            )

            # Build document
            story = []

            # Lawyer header
            if config.get("lawyer_name"):
                story.append(Paragraph(f"<b>{config['lawyer_name']}</b>", header_style))
            if config.get("designation"):
                story.append(Paragraph(config['designation'], header_style))
            if config.get("enrollment_no"):
                story.append(Paragraph(f"Enrollment No: {config['enrollment_no']}", header_style))
            if config.get("address"):
                story.append(Paragraph(config['address'], header_style))
            if config.get("contact"):
                story.append(Paragraph(config['contact'], header_style))

            story.append(Spacer(1, 0.3 * inch))

            # Content - split by lines and add as paragraphs
            for line in content.split('\n'):
                line = line.strip()
                if not line:
                    story.append(Spacer(1, 0.1 * inch))
                elif line.startswith('LEGAL OPINION') or line.startswith('SCHEDULE') or \
                     line.startswith('OWNERSHIP') or line.startswith('TITLE') or \
                     line.startswith('COMPLIANCE') or line.startswith('OBSERVATIONS') or \
                     line.startswith('OPINION'):
                    story.append(Spacer(1, 0.15 * inch))
                    story.append(Paragraph(f"<b>{line}</b>", body_style))
                else:
                    # Clean any remaining markdown
                    line = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', line)
                    line = re.sub(r'\*(.+?)\*', r'<i>\1</i>', line)
                    story.append(Paragraph(line, body_style))

            doc.build(story)
            return pdf_path

        except ImportError:
            # Fallback: save as text if reportlab not available
            txt_path = output_dir / "Legal_Opinion.txt"
            txt_path.write_text(content)
            return txt_path

    # ─────────────────────────────────────────────────────────────
    # REJECT - Regenerate with Feedback
    # ─────────────────────────────────────────────────────────────

    async def reject_and_regenerate(
        self,
        previous_opinion: str,
        user_prompt: str,
        context: str,
        iteration: int
    ) -> dict:
        """Regenerate opinion based on lawyer's feedback"""
        start = time.time()

        prompt = PROMPT_REJECT.format(
            previous_opinion=previous_opinion,
            user_prompt=user_prompt,
            context=context
        )

        new_opinion = self._call_llm(prompt)
        verdict = self._extract_verdict(new_opinion)

        # Save this iteration
        self._save_iteration(iteration, new_opinion, "reject", user_prompt)

        return {
            "opinion": new_opinion,
            "verdict": verdict,
            "iteration": iteration,
            "processing_time_seconds": round(time.time() - start, 2)
        }

    # ─────────────────────────────────────────────────────────────
    # ADD DOCS - Regenerate with New Documents
    # ─────────────────────────────────────────────────────────────

    async def regenerate_with_new_docs(
        self,
        previous_opinion: str,
        new_docs_context: str,
        full_context: str,
        user_prompt: str,
        iteration: int
    ) -> dict:
        """Regenerate opinion with additional documents"""
        start = time.time()

        prompt = PROMPT_ADD_DOCS.format(
            previous_opinion=previous_opinion,
            new_docs_context=new_docs_context,
            full_context=full_context,
            user_prompt=user_prompt or "No additional notes"
        )

        new_opinion = self._call_llm(prompt)
        verdict = self._extract_verdict(new_opinion)

        # Save this iteration
        self._save_iteration(iteration, new_opinion, "add_docs", user_prompt)

        return {
            "opinion": new_opinion,
            "verdict": verdict,
            "iteration": iteration,
            "processing_time_seconds": round(time.time() - start, 2)
        }

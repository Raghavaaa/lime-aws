"""Stage 3: Filter OCR output"""
import re
import time
import json
import logging
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)


class FilterStage:
    STAGE_NAME = "03_filter"

    def __init__(self, session_path: Path):
        self.output_dir = session_path / self.STAGE_NAME
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def clean_value(self, val):
        if val is None:
            return None
        val = str(val).strip()
        return None if val.upper() == 'NA' or val == '' else val

    def clean_text(self, text):
        if text is None:
            return ""
        text = str(text)
        text = re.sub(r'<[0-9a-fA-F]+>', '', text)
        text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', text)
        text = re.sub(r'(\bNA\n){3,}', '', text)
        text = re.sub(r'\n{3,}', '\n\n', text)
        return text.strip()

    def clean_list(self, items):
        seen = set()
        return [v for v in (str(i).strip() for i in (items or []) if i)
                if v.upper() != 'NA' and v not in seen and not seen.add(v)]

    def run(self, ocr_result):
        start = time.time()
        pages = ocr_result.get("output", {}).get("pages", [])

        cleaned = []
        for p in pages:
            c = {
                "page": p.get("page", 0),
                "doc_type": self.clean_value(p.get("doc_type")),
                "text_english": self.clean_text(p.get("text_english", "")),
                "text_kannada": self.clean_text(p.get("text_kannada", "")),
                "names": self.clean_list(p.get("names")),
                "dates": self.clean_list(p.get("dates")),
                "amounts": self.clean_list(p.get("amounts")),
                "survey_numbers": self.clean_list(p.get("survey_numbers")),
                "addresses": self.clean_list(p.get("addresses")),
                "key_data": {k: v for k, v in p.get("key_data", {}).items()
                            if self.clean_value(v)}
            }
            if any([c["text_english"], c["text_kannada"], c["names"],
                    c["dates"], c["amounts"]]):
                cleaned.append(c)

        # Build LLM context
        lines = []
        for p in cleaned:
            lines.append(f"\n=== Page {p['page']} ===")
            if p.get("doc_type"):
                lines.append(f"Document: {p['doc_type']}")
            if p.get("names"):
                lines.append(f"Names: {', '.join(p['names'])}")
            if p.get("dates"):
                lines.append(f"Dates: {', '.join(p['dates'])}")
            if p.get("amounts"):
                lines.append(f"Amounts: {', '.join(p['amounts'])}")
            if p.get("survey_numbers"):
                lines.append(f"Survey: {', '.join(p['survey_numbers'])}")
            if p.get("text_kannada"):
                lines.append(f"\nKannada:\n{p['text_kannada']}")
            if p.get("text_english"):
                lines.append(f"\nEnglish:\n{p['text_english']}")

        llm_context = "\n".join(lines)

        result = {
            "stage": self.STAGE_NAME,
            "created_at": datetime.now().isoformat(),
            "processing_time_seconds": round(time.time() - start, 2),
            "output": {
                "total_pages": len(pages),
                "pages_with_data": len(cleaned),
                "cleaned_pages": cleaned,
                "llm_context": llm_context,
                "llm_context_length": len(llm_context)
            }
        }
        (self.output_dir / "stage_output.json").write_text(
            json.dumps(result, indent=2, ensure_ascii=False)
        )
        (self.output_dir / "llm_context.txt").write_text(llm_context)
        return result

"""Stage 2: Gemini OCR per page"""
import os
import time
import json
import logging
from datetime import datetime
from pathlib import Path
import google.generativeai as genai

logger = logging.getLogger(__name__)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)

OCR_PROMPT = '''Extract all text and data from this Karnataka property document page. Return JSON:
{"page": N, "doc_type": "type", "text_english": "...", "text_kannada": "...", "names": [], "dates": [], "amounts": [], "survey_numbers": [], "addresses": [], "key_data": {}}'''


class GeminiOCRStage:
    STAGE_NAME = "02_gemini_ocr"

    def __init__(self, session_path: Path):
        self.output_dir = session_path / self.STAGE_NAME
        self.output_dir.mkdir(parents=True, exist_ok=True)
        if not GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY not set")
        self.model = genai.GenerativeModel('gemini-2.0-flash-exp')

    async def run(self, image_paths):
        start = time.time()
        pages = []

        for idx, img_path in enumerate(image_paths):
            img_data = Path(img_path).read_bytes()
            resp = self.model.generate_content([
                OCR_PROMPT.replace("N", str(idx+1)),
                {"mime_type": "image/png", "data": img_data}
            ])
            text = resp.text.strip()
            if text.startswith("```"):
                text = text.split("```")[1].lstrip("json").strip()

            try:
                page_data = json.loads(text)
            except:
                page_data = {
                    "page": idx+1,
                    "doc_type": "Unknown",
                    "text_english": text,
                    "text_kannada": "",
                    "names": [],
                    "dates": [],
                    "amounts": [],
                    "survey_numbers": [],
                    "addresses": [],
                    "key_data": {}
                }

            page_data["page"] = idx + 1
            pages.append(page_data)
            (self.output_dir / f"page_{idx+1:03d}.json").write_text(
                json.dumps(page_data, indent=2, ensure_ascii=False)
            )

        result = {
            "stage": self.STAGE_NAME,
            "created_at": datetime.now().isoformat(),
            "processing_time_seconds": round(time.time() - start, 2),
            "output": {
                "total_pages": len(pages),
                "total_tokens": sum(len(str(p)) for p in pages),
                "pages": pages
            }
        }
        (self.output_dir / "stage_output.json").write_text(
            json.dumps(result, indent=2, ensure_ascii=False)
        )
        return result

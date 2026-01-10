"""Stage 1: Split PDF into pages"""
import time
import json
import logging
from datetime import datetime
from pathlib import Path
import fitz  # PyMuPDF

logger = logging.getLogger(__name__)


class SplitPagesStage:
    STAGE_NAME = "01_split_pages"

    def __init__(self, session_path: Path):
        self.output_dir = session_path / self.STAGE_NAME
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def run(self, pdf_bytes: bytes, filename: str):
        start = time.time()
        doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        image_paths = []

        for i, page in enumerate(doc):
            pix = page.get_pixmap(dpi=200)
            img_path = self.output_dir / f"page_{i+1:03d}.png"
            pix.save(str(img_path))
            image_paths.append(str(img_path))

        doc.close()

        result = {
            "stage": self.STAGE_NAME,
            "created_at": datetime.now().isoformat(),
            "processing_time_seconds": round(time.time() - start, 2),
            "output": {
                "total_pages": len(image_paths),
                "image_paths": image_paths,
                "filename": filename
            }
        }
        (self.output_dir / "stage_output.json").write_text(json.dumps(result, indent=2))
        return result

"""
Document Pipeline Orchestrator - Coordinates all processing steps
Main entry point for Property Opinion v2
"""

import os
import uuid
import logging
import asyncio
from pathlib import Path
from typing import List, Dict, Any, Optional, Union
from dataclasses import dataclass, field
from datetime import datetime
import tempfile
import httpx

from .preprocessor import DocumentPreprocessor
from .ocr_hybrid import HybridOCR, OCRResult
from .name_resolver import NameResolver
from .entity_extractor import PropertyEntityExtractor
from .table_extractor import TableExtractor
from .reference_tracker import ReferenceTracker

logger = logging.getLogger(__name__)


@dataclass
class ProcessedDocument:
    """Result of processing a single document."""
    document_id: str
    filename: str
    page_count: int
    ocr_results: List[OCRResult]
    extracted_entities: Dict[str, Any]
    tables: List[Dict]
    name_variations: Dict[str, List[str]]
    reference_tracker: ReferenceTracker
    full_text: str
    processing_time: float
    quality_metrics: Dict[str, Any]


@dataclass
class PipelineResult:
    """Result of processing all documents."""
    documents: List[ProcessedDocument]
    combined_entities: Dict[str, Any]
    all_name_variations: Dict[str, List[str]]
    opinion: Optional[str] = None
    references_report: Optional[Dict] = None
    total_processing_time: float = 0


class DocumentPipeline:
    """
    Main pipeline for processing property documents.

    Steps:
    1. Preprocess (clean dirty docs)
    2. OCR (hybrid: Surya + DeepSeek-VL2)
    3. Table extraction
    4. Entity extraction
    5. Name resolution
    6. Reference tracking
    7. Opinion generation
    """

    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}
        self.preprocessor = DocumentPreprocessor()
        self.ocr = HybridOCR()
        self.name_resolver = NameResolver()
        self.entity_extractor = PropertyEntityExtractor()
        self.table_extractor = TableExtractor()
        self.deepseek_api_key = os.getenv("DEEPSEEK_API_KEY")

    async def process_documents(
        self,
        file_paths: List[Union[str, Path]],
        specific_concerns: Optional[str] = None
    ) -> PipelineResult:
        """
        Process multiple documents through the pipeline.

        Args:
            file_paths: List of document file paths
            specific_concerns: Optional specific concerns from lawyer

        Returns:
            PipelineResult with all processed data
        """
        import time
        start_time = time.time()

        processed_docs = []
        all_names = []
        all_entities = []

        for file_path in file_paths:
            try:
                doc = await self._process_single_document(file_path)
                processed_docs.append(doc)

                # Collect names for cross-document resolution
                for entity_type in ["sellers", "buyers", "witnesses"]:
                    for party in doc.extracted_entities.get("parties", {}).get(entity_type, []):
                        if party.get("name"):
                            all_names.append(party["name"])

                all_entities.append(doc.extracted_entities)

            except Exception as e:
                logger.error(f"Failed to process {file_path}: {e}")
                continue

        # Resolve names across all documents
        all_name_variations = self.name_resolver.resolve_all(all_names)
        name_variations_dict = {
            canonical: resolved.variations
            for canonical, resolved in all_name_variations.items()
        }

        # Combine entities
        combined_entities = self._merge_entities(all_entities)

        # Generate opinion
        opinion = None
        if processed_docs:
            opinion = await self._generate_opinion(
                processed_docs,
                combined_entities,
                name_variations_dict,
                specific_concerns
            )

        # Generate references report
        references_report = self._generate_combined_references(processed_docs)

        total_time = time.time() - start_time

        return PipelineResult(
            documents=processed_docs,
            combined_entities=combined_entities,
            all_name_variations=name_variations_dict,
            opinion=opinion,
            references_report=references_report,
            total_processing_time=total_time
        )

    async def _process_single_document(
        self,
        file_path: Union[str, Path]
    ) -> ProcessedDocument:
        """Process a single document through the pipeline."""
        import time
        start_time = time.time()

        file_path = Path(file_path)
        document_id = str(uuid.uuid4())[:8]
        tracker = ReferenceTracker(document_id)

        # Convert to images if PDF
        images = await self._get_images(file_path)

        # Process each page
        ocr_results = []
        full_text_parts = []
        all_tables = []

        # Limit to first 5 pages for speed (can be configured)
        max_pages = self.config.get("max_pages", 5)
        for page_num, image in enumerate(images[:max_pages], 1):
            # Preprocess
            cleaned_image, quality = self.preprocessor.process_for_ocr(image)

            # OCR
            ocr_result = await self.ocr.extract_text(cleaned_image, page_number=page_num)
            ocr_results.append(ocr_result)
            full_text_parts.append(ocr_result.text)

            # Track OCR zones
            for zone in ocr_result.zones:
                if zone.get("text"):
                    tracker.add_field(
                        field_name=f"ocr_zone_p{page_num}",
                        value=zone["text"][:100],
                        page=page_num,
                        bbox=tuple(zone["bbox"]) if zone.get("bbox") else None,
                        confidence=zone.get("confidence", 0.8),
                        ocr_provider=ocr_result.provider.value
                    )

        full_text = "\n\n".join(full_text_parts)

        # Extract tables from PDF if applicable
        if file_path.suffix.lower() == ".pdf":
            tables = self.table_extractor.extract_from_pdf(file_path)
            all_tables = [
                {
                    "page": t.page,
                    "headers": t.headers,
                    "rows": t.rows,
                    "type": t.table_type,
                    "confidence": t.confidence
                }
                for t in tables
            ]

        # Extract entities
        entities = self.entity_extractor.extract_all(full_text)
        doc_type = self.entity_extractor.classify_document_type(full_text)
        structured_entities = self.entity_extractor.to_structured_output(entities, doc_type)

        # Track extracted entities
        for entity_list in entities.values():
            for entity in entity_list:
                tracker.add_field(
                    field_name=entity.entity_type,
                    value=entity.value,
                    page=entity.page,
                    text_snippet=entity.raw_text,
                    confidence=entity.confidence
                )

        # Extract names for resolution
        all_names = []
        for party_type in ["sellers", "buyers", "witnesses"]:
            for party in structured_entities.get("parties", {}).get(party_type, []):
                if party.get("name"):
                    all_names.append(party["name"])

        name_variations = self.name_resolver.resolve_all(all_names)

        processing_time = time.time() - start_time

        return ProcessedDocument(
            document_id=document_id,
            filename=file_path.name,
            page_count=len(images),
            ocr_results=ocr_results,
            extracted_entities=structured_entities,
            tables=all_tables,
            name_variations={k: v.variations for k, v in name_variations.items()},
            reference_tracker=tracker,
            full_text=full_text,
            processing_time=processing_time,
            quality_metrics={
                "avg_ocr_confidence": sum(r.confidence for r in ocr_results) / max(len(ocr_results), 1),
                "pages_processed": len(images),
                "tables_found": len(all_tables),
                "entities_extracted": sum(len(e) for e in entities.values())
            }
        )

    async def _get_images(self, file_path: Path) -> List:
        """Convert file to list of PIL Images."""
        from PIL import Image
        import io

        if file_path.suffix.lower() == ".pdf":
            # Try PyMuPDF first (already installed)
            try:
                import fitz  # PyMuPDF
                doc = fitz.open(str(file_path))
                images = []
                for page_num in range(len(doc)):
                    page = doc[page_num]
                    # Render at 200 DPI
                    mat = fitz.Matrix(200/72, 200/72)
                    pix = page.get_pixmap(matrix=mat)
                    img_data = pix.tobytes("png")
                    img = Image.open(io.BytesIO(img_data))
                    images.append(img)
                doc.close()
                return images
            except ImportError:
                pass

            # Fallback to pdf2image
            try:
                from pdf2image import convert_from_path
                images = convert_from_path(str(file_path), dpi=200)
                return images
            except ImportError:
                logger.warning("Neither PyMuPDF nor pdf2image available")
                return []
        else:
            # Single image
            try:
                return [Image.open(file_path)]
            except Exception as e:
                logger.error(f"Failed to open image: {e}")
                return []

    def _merge_entities(self, entity_lists: List[Dict]) -> Dict[str, Any]:
        """Merge entities from multiple documents."""
        merged = {
            "document_type": "multiple_documents",
            "parties": {"sellers": [], "buyers": [], "witnesses": []},
            "dates": {},
            "consideration": {},
            "property": {"identifiers": {}, "boundaries": {}},
            "registration": {}
        }

        for entities in entity_lists:
            # Merge parties
            for party_type in ["sellers", "buyers", "witnesses"]:
                merged["parties"][party_type].extend(
                    entities.get("parties", {}).get(party_type, [])
                )

            # Merge dates (keep first non-null)
            for key, value in entities.get("dates", {}).items():
                if key not in merged["dates"] and value:
                    merged["dates"][key] = value

            # Merge consideration
            for key, value in entities.get("consideration", {}).items():
                if key not in merged["consideration"] and value:
                    merged["consideration"][key] = value

            # Merge property details
            for key, value in entities.get("property", {}).get("identifiers", {}).items():
                if key not in merged["property"]["identifiers"]:
                    merged["property"]["identifiers"][key] = value

            for key, value in entities.get("property", {}).get("boundaries", {}).items():
                if key not in merged["property"]["boundaries"]:
                    merged["property"]["boundaries"][key] = value

            # Merge registration
            for key, value in entities.get("registration", {}).items():
                if key not in merged["registration"]:
                    merged["registration"][key] = value

        return merged

    async def _generate_opinion(
        self,
        documents: List[ProcessedDocument],
        entities: Dict[str, Any],
        name_variations: Dict[str, List[str]],
        specific_concerns: Optional[str]
    ) -> str:
        """Generate legal opinion using DeepSeek with V1's lawyer-approved template."""

        # Combine full text from all documents (up to 55000 chars like V1)
        combined_text_parts = []
        for doc in documents:
            combined_text_parts.append(f"=== Document: {doc.filename} ===")
            combined_text_parts.append(doc.full_text)

        combined_text = "\n\n".join(combined_text_parts)

        # Use V1's lawyer-approved template
        template_instruction = """
Legal Opinion – Property Document Verification

START with a good greeting welcome note.

Analyze the following documents carefully and prepare a professional legal opinion. Some may be in Kannada; translate them accurately into English before analysis. The opinion must be clear, formal, and between 700 and 1000 words. Avoid special characters or bullet points.

Documents for Review (check in this sequence):
1. Sale Deed
2. Encumbrance Certificate (EC)
3. Khata Certificate and Extract
4. Tax Paid Receipts
5. Record of Rights (RTC)
6. Betterment Charges Receipt
7. DC Conversion Order
8. Legal Heirship Certificate
9. CTS Extract

Instructions:

PARAGRAPH 1 - PROPERTY OWNERS (with header):
Begin by listing the names of the current owner or owners as shown in the Sale Deed and supporting records. List each name VERTICALLY (one per line).

PARAGRAPH 2 - PROPERTY SCHEDULE (with header):
List the schedule of the property (survey number, location, extent, boundaries).

PARAGRAPH 3 - CHRONOLOGY OF EVENTS (with header):
Mention all important years and dates that appear in the documents, such as registration, tax payments, khata transfer, and DC conversion. Get as many dates and events as possible and list the events ONE BY ONE VERTICALLY.

SUBSEQUENT PARAGRAPHS (each with header):
- Examine each document and verify the chain of ownership, accuracy, and completeness. Note any missing or inconsistent documents.
- Check whether the property has been legally converted for non-agricultural use and whether all statutory dues and betterment charges are paid.
- Where inheritance applies, confirm the validity of the Legal Heirship Certificate and whether all heirs have transferred their rights.
- Verify the Encumbrance Certificate to ensure there are no pending loans, claims, or encumbrances.

SCORING SYSTEM:
- If proper Sale Deed is present: 50% confidence level
- If EC or Tax Paid receipts present: 75% confidence level
- Request any documents not furnished

CONCLUSION (with header):
Provide a clear summary stating whether the ownership and title appear valid and whether the property is suitable for sale, mortgage, or investment. Mention any missing documents or risks briefly.

IMPORTANT:
- Each paragraph MUST have a header
- Use professional, factual, and neutral tone
- The opinion should read like a formal legal report
- Balanced, complete, and suitable for institutional use
- NO special characters or bullet points
"""

        # Build prompt with V1's structure
        prompt = f"""
{template_instruction}

DOCUMENT TEXT:
{combined_text[:55000]}

{f"SPECIFIC CONCERNS FROM LAWYER: {specific_concerns}" if specific_concerns else ""}

CRITICAL RULES - DO NOT VIOLATE:
1. NO asterisks ** or * anywhere
2. NO bullet points • or -
3. NO markdown formatting
4. Plain text ONLY with paragraph headers
5. 700-1000 words
6. Follow the structure EXACTLY as instructed above
"""

        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                response = await client.post(
                    "https://api.deepseek.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {self.deepseek_api_key}"},
                    json={
                        "model": "deepseek-chat",
                        "messages": [{"role": "user", "content": prompt}],
                        "max_tokens": 4096,
                        "temperature": 0.3
                    }
                )

                if response.status_code == 200:
                    result = response.json()
                    return result["choices"][0]["message"]["content"]
                else:
                    logger.error(f"DeepSeek API error: {response.text}")
                    return f"Error generating opinion: {response.status_code}"

        except Exception as e:
            logger.error(f"Opinion generation failed: {e}")
            return f"Error generating opinion: {str(e)}"

    def _generate_combined_references(self, documents: List[ProcessedDocument]) -> Dict:
        """Generate combined references report."""
        report = {
            "total_documents": len(documents),
            "total_pages": sum(d.page_count for d in documents),
            "documents": [],
            "review_items": []
        }

        for doc in documents:
            doc_report = doc.reference_tracker.generate_report()
            report["documents"].append({
                "document_id": doc.document_id,
                "filename": doc.filename,
                "summary": doc_report["summary"],
                "review_required": doc_report["review_required"]
            })

            report["review_items"].extend([
                {**item, "document": doc.filename}
                for item in doc_report["review_required"]
            ])

        return report

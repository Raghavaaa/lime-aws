"""
Property Entity Extractor - Extract legal entities from property documents
Extracts: parties, dates, amounts, property details, registration info
"""

import re
import logging
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
from datetime import datetime
import json

logger = logging.getLogger(__name__)


@dataclass
class ExtractedEntity:
    """An extracted entity with metadata."""
    entity_type: str
    value: Any
    raw_text: str
    confidence: float = 1.0
    page: int = 0
    position: Optional[tuple] = None  # (start, end) in text


class PropertyEntityExtractor:
    """
    Extract legal entities from property documents.

    Entities:
    - Parties (seller, buyer, witness)
    - Dates (execution, registration)
    - Amounts (sale price, stamp duty)
    - Property details (survey no, area, boundaries)
    - Registration details (book no, document no)
    """

    def __init__(self):
        self.date_formats = [
            r"\d{1,2}[-/\.]\d{1,2}[-/\.]\d{2,4}",
            r"\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{2,4}",
            r"\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{2,4}",
        ]

        self.amount_patterns = [
            r"(?:Rs\.?|₹|INR)\s*([\d,]+(?:\.\d{2})?)",
            r"([\d,]+)\s*(?:rupees|Rs\.?)",
            r"(?:consideration|amount|price|value)\s*(?:of|:)?\s*(?:Rs\.?|₹)?\s*([\d,]+)",
        ]

    def extract_all(self, text: str, page: int = 1) -> Dict[str, List[ExtractedEntity]]:
        """
        Extract all entities from document text.

        Returns:
            Dict with entity types as keys and lists of ExtractedEntity as values
        """
        entities = {
            "parties": self.extract_parties(text, page),
            "dates": self.extract_dates(text, page),
            "amounts": self.extract_amounts(text, page),
            "property": self.extract_property_details(text, page),
            "registration": self.extract_registration_details(text, page),
        }

        return entities

    def extract_parties(self, text: str, page: int = 1) -> List[ExtractedEntity]:
        """Extract party information (sellers, buyers, witnesses)."""
        entities = []

        # Seller patterns
        seller_patterns = [
            r"(?:seller|vendor|first\s+party|transferor)[s]?\s*[:\-]?\s*([^\n,]+(?:s/o|d/o|w/o)[^\n]+)",
            r"(?:sold\s+by|transfer(?:red)?\s+by)\s+([^\n,]+(?:s/o|d/o|w/o)[^\n]+)",
            r"(?:Shri|Smt|Mr|Mrs)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3})\s*,?\s*(?:the\s+)?(?:seller|vendor)",
        ]

        for pattern in seller_patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                entities.append(ExtractedEntity(
                    entity_type="seller",
                    value=match.group(1).strip(),
                    raw_text=match.group(0),
                    confidence=0.85,
                    page=page,
                    position=(match.start(), match.end())
                ))

        # Buyer patterns
        buyer_patterns = [
            r"(?:buyer|purchaser|second\s+party|transferee)[s]?\s*[:\-]?\s*([^\n,]+(?:s/o|d/o|w/o)[^\n]+)",
            r"(?:purchased\s+by|transfer(?:red)?\s+to)\s+([^\n,]+(?:s/o|d/o|w/o)[^\n]+)",
            r"(?:Shri|Smt|Mr|Mrs)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3})\s*,?\s*(?:the\s+)?(?:buyer|purchaser)",
        ]

        for pattern in buyer_patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                entities.append(ExtractedEntity(
                    entity_type="buyer",
                    value=match.group(1).strip(),
                    raw_text=match.group(0),
                    confidence=0.85,
                    page=page,
                    position=(match.start(), match.end())
                ))

        # Witness patterns
        witness_patterns = [
            r"witness(?:es)?\s*[:\-]?\s*\d*\.?\s*([^\n]+)",
            r"(?:attested|signed)\s+(?:by|in\s+presence\s+of)\s*[:\-]?\s*([^\n]+)",
        ]

        for pattern in witness_patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                entities.append(ExtractedEntity(
                    entity_type="witness",
                    value=match.group(1).strip()[:100],
                    raw_text=match.group(0)[:150],
                    confidence=0.8,
                    page=page,
                    position=(match.start(), match.end())
                ))

        return entities

    def extract_dates(self, text: str, page: int = 1) -> List[ExtractedEntity]:
        """Extract dates from document."""
        entities = []

        # Find all date-like patterns
        for pattern in self.date_formats:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                date_str = match.group(0)

                # Try to determine date type from context
                context_start = max(0, match.start() - 50)
                context = text[context_start:match.start()].lower()

                if "execution" in context or "executed" in context:
                    date_type = "execution_date"
                elif "registration" in context or "registered" in context:
                    date_type = "registration_date"
                elif "valid" in context or "expir" in context:
                    date_type = "validity_date"
                else:
                    date_type = "date"

                entities.append(ExtractedEntity(
                    entity_type=date_type,
                    value=date_str,
                    raw_text=text[context_start:match.end()],
                    confidence=0.9,
                    page=page,
                    position=(match.start(), match.end())
                ))

        return entities

    def extract_amounts(self, text: str, page: int = 1) -> List[ExtractedEntity]:
        """Extract monetary amounts from document."""
        entities = []

        for pattern in self.amount_patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                amount_str = match.group(1) if match.lastindex else match.group(0)
                amount_str = amount_str.replace(",", "")

                try:
                    amount = float(amount_str)
                except ValueError:
                    continue

                # Determine amount type from context
                context_start = max(0, match.start() - 100)
                context = text[context_start:match.start()].lower()

                if "stamp" in context:
                    amount_type = "stamp_duty"
                elif "registration" in context and "fee" in context:
                    amount_type = "registration_fee"
                elif any(word in context for word in ["consideration", "sale", "price", "purchase"]):
                    amount_type = "sale_consideration"
                else:
                    amount_type = "amount"

                entities.append(ExtractedEntity(
                    entity_type=amount_type,
                    value=amount,
                    raw_text=match.group(0),
                    confidence=0.9,
                    page=page,
                    position=(match.start(), match.end())
                ))

        return entities

    def extract_property_details(self, text: str, page: int = 1) -> List[ExtractedEntity]:
        """Extract property details (survey no, area, boundaries)."""
        entities = []

        # Survey/Plot/Khasra number
        survey_patterns = [
            (r"(?:survey|s\.?\s*no\.?)\s*[:\-]?\s*(\d+[\/\-]?\d*)", "survey_number"),
            (r"(?:plot|p\.?\s*no\.?)\s*[:\-]?\s*(\d+[\/\-]?\d*)", "plot_number"),
            (r"(?:khasra|kh\.?\s*no\.?)\s*[:\-]?\s*(\d+[\/\-]?\d*)", "khasra_number"),
            (r"(?:gat|gat\.?\s*no\.?)\s*[:\-]?\s*(\d+[\/\-]?\d*)", "gat_number"),
        ]

        for pattern, entity_type in survey_patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                entities.append(ExtractedEntity(
                    entity_type=entity_type,
                    value=match.group(1),
                    raw_text=match.group(0),
                    confidence=0.9,
                    page=page,
                    position=(match.start(), match.end())
                ))

        # Area
        area_patterns = [
            r"(\d+(?:\.\d+)?)\s*(sq\.?\s*(?:ft|feet|meter|metre|yard)s?)",
            r"(\d+(?:\.\d+)?)\s*(acre|hectare|guntha|bigha|are)s?",
        ]

        for pattern in area_patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                entities.append(ExtractedEntity(
                    entity_type="area",
                    value={"value": float(match.group(1)), "unit": match.group(2)},
                    raw_text=match.group(0),
                    confidence=0.85,
                    page=page,
                    position=(match.start(), match.end())
                ))

        # Boundaries
        boundary_patterns = [
            (r"(?:north|उत्तर)\s*[:\-]?\s*([^\n,;]{3,100})", "north"),
            (r"(?:south|दक्षिण)\s*[:\-]?\s*([^\n,;]{3,100})", "south"),
            (r"(?:east|पूर्व)\s*[:\-]?\s*([^\n,;]{3,100})", "east"),
            (r"(?:west|पश्चिम)\s*[:\-]?\s*([^\n,;]{3,100})", "west"),
        ]

        for pattern, direction in boundary_patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                entities.append(ExtractedEntity(
                    entity_type=f"boundary_{direction}",
                    value=match.group(1).strip(),
                    raw_text=match.group(0),
                    confidence=0.8,
                    page=page,
                    position=(match.start(), match.end())
                ))

        return entities

    def extract_registration_details(self, text: str, page: int = 1) -> List[ExtractedEntity]:
        """Extract registration details (book no, document no, SRO)."""
        entities = []

        patterns = [
            (r"(?:book|बुक)\s*(?:no\.?|number)\s*[:\-]?\s*(\d+[\/\-]?\d*)", "book_number"),
            (r"(?:document|doc\.?|दस्तावेज)\s*(?:no\.?|number)\s*[:\-]?\s*(\d+[\/\-]?\d*)", "document_number"),
            (r"(?:serial|sr\.?)\s*(?:no\.?|number)\s*[:\-]?\s*(\d+[\/\-]?\d*)", "serial_number"),
            (r"(?:sub[\-\s]?registrar|SRO)\s*(?:office)?\s*[:\-]?\s*([A-Za-z\s]+)", "sub_registrar_office"),
        ]

        for pattern, entity_type in patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                entities.append(ExtractedEntity(
                    entity_type=entity_type,
                    value=match.group(1).strip(),
                    raw_text=match.group(0),
                    confidence=0.9,
                    page=page,
                    position=(match.start(), match.end())
                ))

        return entities

    def classify_document_type(self, text: str) -> str:
        """Classify the type of property document."""
        text_lower = text.lower()

        document_types = {
            "sale_deed": ["sale deed", "conveyance deed", "विक्रय पत्र"],
            "gift_deed": ["gift deed", "दान पत्र", "hiba"],
            "lease_deed": ["lease deed", "rent agreement", "पट्टा"],
            "mortgage_deed": ["mortgage", "hypothecation", "बंधक"],
            "partition_deed": ["partition deed", "बंटवारा"],
            "power_of_attorney": ["power of attorney", "poa", "मुख्तारनामा"],
            "will": ["will", "testament", "वसीयत"],
            "agreement_to_sell": ["agreement to sell", "बिक्री का करार"],
            "release_deed": ["release deed", "relinquishment"],
            "exchange_deed": ["exchange deed", "विनिमय"],
        }

        for doc_type, keywords in document_types.items():
            if any(keyword in text_lower for keyword in keywords):
                return doc_type

        return "unknown"

    def to_structured_output(
        self,
        entities: Dict[str, List[ExtractedEntity]],
        document_type: str
    ) -> Dict[str, Any]:
        """Convert extracted entities to structured JSON output."""
        output = {
            "document_type": document_type,
            "parties": {
                "sellers": [],
                "buyers": [],
                "witnesses": []
            },
            "dates": {},
            "consideration": {},
            "property": {
                "identifiers": {},
                "area": None,
                "boundaries": {}
            },
            "registration": {},
            "confidence_summary": {
                "high": 0,
                "medium": 0,
                "low": 0
            }
        }

        # Process parties
        for entity in entities.get("parties", []):
            if entity.entity_type == "seller":
                output["parties"]["sellers"].append({
                    "name": entity.value,
                    "confidence": entity.confidence,
                    "page": entity.page
                })
            elif entity.entity_type == "buyer":
                output["parties"]["buyers"].append({
                    "name": entity.value,
                    "confidence": entity.confidence,
                    "page": entity.page
                })
            elif entity.entity_type == "witness":
                output["parties"]["witnesses"].append({
                    "name": entity.value,
                    "confidence": entity.confidence,
                    "page": entity.page
                })

        # Process dates
        for entity in entities.get("dates", []):
            output["dates"][entity.entity_type] = {
                "value": entity.value,
                "confidence": entity.confidence,
                "page": entity.page
            }

        # Process amounts
        for entity in entities.get("amounts", []):
            output["consideration"][entity.entity_type] = {
                "value": entity.value,
                "confidence": entity.confidence,
                "page": entity.page
            }

        # Process property details
        for entity in entities.get("property", []):
            if "boundary" in entity.entity_type:
                direction = entity.entity_type.replace("boundary_", "")
                output["property"]["boundaries"][direction] = {
                    "value": entity.value,
                    "confidence": entity.confidence,
                    "page": entity.page
                }
            elif entity.entity_type == "area":
                output["property"]["area"] = {
                    "value": entity.value,
                    "confidence": entity.confidence,
                    "page": entity.page
                }
            else:
                output["property"]["identifiers"][entity.entity_type] = {
                    "value": entity.value,
                    "confidence": entity.confidence,
                    "page": entity.page
                }

        # Process registration details
        for entity in entities.get("registration", []):
            output["registration"][entity.entity_type] = {
                "value": entity.value,
                "confidence": entity.confidence,
                "page": entity.page
            }

        # Calculate confidence summary
        all_entities = []
        for entity_list in entities.values():
            all_entities.extend(entity_list)

        for entity in all_entities:
            if entity.confidence >= 0.9:
                output["confidence_summary"]["high"] += 1
            elif entity.confidence >= 0.7:
                output["confidence_summary"]["medium"] += 1
            else:
                output["confidence_summary"]["low"] += 1

        return output


# Convenience function
def extract_entities(text: str, page: int = 1) -> Dict[str, Any]:
    """Quick entity extraction."""
    extractor = PropertyEntityExtractor()
    entities = extractor.extract_all(text, page)
    doc_type = extractor.classify_document_type(text)
    return extractor.to_structured_output(entities, doc_type)

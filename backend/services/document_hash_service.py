"""
Document Hash and Fragmentation Service
Ensures deterministic document identification and reuse
Version: 1.0
Date: November 8, 2025

Core principle: Same document hash → same canonical JSON → same opinion
"""

import hashlib
import json
import logging
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from datetime import datetime
import PyPDF2
import fitz  # PyMuPDF for layout analysis

logger = logging.getLogger(__name__)


class DocumentHashService:
    """
    Deterministic document hashing and fragmentation
    Prevents OCR randomness by using content-based hashing
    """
    
    def __init__(self, workspace_dir: str = "./workspace"):
        self.workspace_dir = Path(workspace_dir)
    
    def compute_document_hash(self, file_path: str) -> str:
        """
        Compute SHA-256 hash of document content
        Same file content = same hash, even if renamed
        
        Returns:
            32-character hex hash (e.g., "a87c91...")
        """
        hasher = hashlib.sha256()
        
        try:
            with open(file_path, 'rb') as f:
                # Read in chunks for memory efficiency
                while chunk := f.read(8192):
                    hasher.update(chunk)
            
            doc_hash = hasher.hexdigest()[:32]  # First 32 chars
            logger.info(f"Document hash computed: {doc_hash}")
            return doc_hash
            
        except Exception as e:
            logger.error(f"Failed to compute hash for {file_path}: {e}")
            raise
    
    def check_hash_exists(self, client_id: str, doc_hash: str) -> bool:
        """
        Check if canonical JSON already exists for this hash
        If yes, skip OCR and reuse cached data
        """
        canonical_path = self.workspace_dir / f"clients/{client_id}/ai_data/canonical/{doc_hash}.json"
        exists = canonical_path.exists()
        
        if exists:
            logger.info(f"✓ Hash {doc_hash} found in cache - reusing canonical data")
        else:
            logger.info(f"✗ Hash {doc_hash} not in cache - will process")
        
        return exists
    
    def get_cached_canonical_json(self, client_id: str, doc_hash: str) -> Optional[Dict]:
        """
        Retrieve cached canonical JSON by hash
        """
        canonical_path = self.workspace_dir / f"clients/{client_id}/ai_data/canonical/{doc_hash}.json"
        
        if not canonical_path.exists():
            return None
        
        try:
            with open(canonical_path, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to read cached canonical JSON: {e}")
            return None
    
    def detect_document_fragments(self, file_path: str) -> List[Dict]:
        """
        Auto-detect and segment document into logical fragments
        
        Detects:
        - Sale Deed sections
        - Encumbrance Certificate pages
        - Tax receipts
        - Family tree documents
        - BDA approvals
        
        Returns:
            List of fragments with UUID and type
        """
        fragments = []
        
        try:
            doc = fitz.open(file_path)
            
            for page_num in range(len(doc)):
                page = doc[page_num]
                text = page.get_text()
                
                # Detect fragment type by keywords
                fragment_type = self._classify_fragment(text)
                
                if fragment_type:
                    fragment_uuid = self._generate_fragment_uuid(page_num, fragment_type)
                    
                    fragments.append({
                        "uuid": fragment_uuid,
                        "type": fragment_type,
                        "page_num": page_num,
                        "text_preview": text[:200]
                    })
            
            logger.info(f"Detected {len(fragments)} fragments in document")
            return fragments
            
        except Exception as e:
            logger.error(f"Fragment detection failed: {e}")
            return []
    
    def _classify_fragment(self, text: str) -> Optional[str]:
        """
        Classify document fragment by content
        """
        text_lower = text.lower()
        
        # Keyword-based classification
        if "sale deed" in text_lower or "conveyance" in text_lower:
            return "SALEDEED"
        elif "encumbrance" in text_lower or "ನಮೂನೆ" in text:
            return "EC"  # Encumbrance Certificate
        elif "tax receipt" in text_lower or "property tax" in text_lower:
            return "TAX"
        elif "family tree" in text_lower or "heir" in text_lower:
            return "FAMILYTREE"
        elif "bda" in text_lower or "development authority" in text_lower:
            return "BDA"
        elif "mutation" in text_lower or "khata" in text_lower:
            return "MUTATION"
        elif "rtc" in text_lower or "record of rights" in text_lower:
            return "RTC"
        
        return None
    
    def _generate_fragment_uuid(self, page_num: int, fragment_type: str) -> str:
        """
        Generate deterministic UUID for fragment
        Format: SALEDEED_001, EC_002, etc.
        """
        return f"{fragment_type}_{page_num:03d}"
    
    def save_segmentation_map(self, client_id: str, doc_hash: str, 
                             fragments: List[Dict]) -> str:
        """
        Save segmentation map to ai_data/segmentation/
        
        Format: {hash}.map
        """
        segmentation_dir = self.workspace_dir / f"clients/{client_id}/ai_data/segmentation"
        segmentation_dir.mkdir(parents=True, exist_ok=True)
        
        map_path = segmentation_dir / f"{doc_hash}.map"
        
        segmentation_data = {
            "document_hash": doc_hash,
            "total_fragments": len(fragments),
            "fragments": fragments,
            "created_at": datetime.utcnow().isoformat()
        }
        
        with open(map_path, 'w') as f:
            json.dump(segmentation_data, f, indent=2)
        
        logger.info(f"Saved segmentation map: {map_path}")
        return str(map_path)
    
    def get_segmentation_map(self, client_id: str, doc_hash: str) -> Optional[Dict]:
        """
        Retrieve segmentation map if exists
        """
        map_path = self.workspace_dir / f"clients/{client_id}/ai_data/segmentation/{doc_hash}.map"
        
        if not map_path.exists():
            return None
        
        try:
            with open(map_path, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to read segmentation map: {e}")
            return None
    
    def should_reprocess(self, client_id: str, file_path: str) -> Tuple[bool, Optional[str]]:
        """
        Determine if document needs reprocessing
        
        Returns:
            (needs_processing, doc_hash)
            - needs_processing: True if OCR needed, False if cached
            - doc_hash: Document hash for reference
        """
        doc_hash = self.compute_document_hash(file_path)
        
        # Check if canonical JSON exists
        canonical_exists = self.check_hash_exists(client_id, doc_hash)
        
        # Check if segmentation map exists
        segmentation_exists = self.get_segmentation_map(client_id, doc_hash) is not None
        
        needs_processing = not (canonical_exists and segmentation_exists)
        
        if not needs_processing:
            logger.info(f"✓ Document {doc_hash} cached - skipping OCR")
        else:
            logger.info(f"✗ Document {doc_hash} needs processing")
        
        return needs_processing, doc_hash
    
    def create_ai_data_structure(self, client_id: str):
        """
        Create ai_data folder structure for client
        
        Structure:
        clients/{client_id}/ai_data/
            canonical/       - Canonical JSON files
            segmentation/    - Segmentation maps
            ocr_cache/       - Raw OCR outputs
            verification/    - Rule-based verification results
            prompts/         - Prompt templates used
            audit/           - Audit logs
        """
        ai_data_dir = self.workspace_dir / f"clients/{client_id}/ai_data"
        
        subdirs = [
            "canonical",
            "segmentation",
            "ocr_cache",
            "verification",
            "prompts",
            "audit"
        ]
        
        for subdir in subdirs:
            (ai_data_dir / subdir).mkdir(parents=True, exist_ok=True)
        
        logger.info(f"Created ai_data structure for client {client_id}")
        return str(ai_data_dir)


# Singleton instance
_hash_service = None

def get_hash_service() -> DocumentHashService:
    """Get singleton instance"""
    global _hash_service
    if _hash_service is None:
        _hash_service = DocumentHashService()
    return _hash_service




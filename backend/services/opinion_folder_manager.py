"""
Opinion Folder Manager
Creates isolated folder for each property opinion
Each opinion = separate timestamped folder

Structure:
  clients/{client_id}/opinions/
    {timestamp_1}/
      uploaded.pdf
      ocr_hidden/
      opinion.pdf
      meta.json
    {timestamp_2}/
      uploaded.pdf
      ocr_hidden/
      opinion.pdf
      meta.json
"""

import json
import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional
import shutil

logger = logging.getLogger(__name__)


class OpinionFolderManager:
    """Manages isolated opinion folders per property"""
    
    def __init__(self, workspace_dir: str = "./workspace"):
        self.workspace_dir = Path(workspace_dir)
    
    def create_new_opinion_folder(self, client_id: str, client_name: str) -> Dict:
        """
        Create NEW opinion folder with timestamp
        Each upload = new folder (no overwriting)
        
        Returns:
            {
                "opinion_id": str (timestamp),
                "folder_path": str,
                "status": "processing"
            }
        """
        # Create timestamp-based ID
        opinion_id = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        
        # Create folder path
        client_folder = self.workspace_dir / f"clients/{client_id}"
        opinion_folder = client_folder / f"opinions/{opinion_id}"
        
        # Create all subdirectories
        opinion_folder.mkdir(parents=True, exist_ok=True)
        (opinion_folder / "ocr_hidden").mkdir(exist_ok=True)
        
        # Create meta.json
        meta = {
            "opinion_id": opinion_id,
            "client_id": client_id,
            "client_name": client_name,
            "created_at": datetime.utcnow().isoformat(),
            "status": "processing",
            "llm_chain": "property_opinion",
            "confidence_score": 0,
            "has_uploaded": False,
            "has_ocr": False,
            "has_opinion": False
        }
        
        meta_path = opinion_folder / "meta.json"
        with open(meta_path, 'w') as f:
            json.dump(meta, f, indent=2)
        
        logger.info(f"Created opinion folder: {opinion_folder}")
        
        return {
            "opinion_id": opinion_id,
            "folder_path": str(opinion_folder),
            "status": "processing"
        }
    
    def save_uploaded_document(self, client_id: str, opinion_id: str, 
                               file_path: str, filename: str) -> str:
        """
        Save uploaded document to opinion folder
        Renames to 'uploaded.pdf' for consistency
        """
        opinion_folder = self.workspace_dir / f"clients/{client_id}/opinions/{opinion_id}"
        
        # Determine extension
        ext = Path(filename).suffix or ".pdf"
        target_path = opinion_folder / f"uploaded{ext}"
        
        # Copy file
        shutil.copy2(file_path, target_path)
        
        # Update meta
        self._update_meta(client_id, opinion_id, {"has_uploaded": True})
        
        logger.info(f"Saved document to opinion folder: {target_path}")
        return str(target_path)
    
    def save_ocr_data(self, client_id: str, opinion_id: str, 
                     ocr_text: str, ocr_metadata: Dict) -> str:
        """
        Save OCR data to hidden folder
        """
        ocr_folder = self.workspace_dir / f"clients/{client_id}/opinions/{opinion_id}/ocr_hidden"
        
        # Save OCR text
        ocr_text_path = ocr_folder / "ocr_text.txt"
        with open(ocr_text_path, 'w', encoding='utf-8') as f:
            f.write(ocr_text)
        
        # Save OCR metadata
        ocr_meta_path = ocr_folder / "ocr_data.json"
        with open(ocr_meta_path, 'w') as f:
            json.dump(ocr_metadata, f, indent=2)
        
        # Update meta
        self._update_meta(client_id, opinion_id, {
            "has_ocr": True,
            "ocr_chars": len(ocr_text),
            "status": "ready"
        })
        
        logger.info(f"Saved OCR data: {ocr_text_path}")
        return str(ocr_text_path)
    
    def save_opinion_pdf(self, client_id: str, opinion_id: str, 
                        opinion_content: str) -> str:
        """
        Save generated opinion as PDF
        """
        opinion_folder = self.workspace_dir / f"clients/{client_id}/opinions/{opinion_id}"
        opinion_path = opinion_folder / "opinion.pdf"
        
        # Generate PDF using reportlab
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
        
        doc = SimpleDocTemplate(str(opinion_path), pagesize=letter)
        styles = getSampleStyleSheet()
        story = []
        
        # Title
        title = Paragraph("<b>PROPERTY LEGAL OPINION</b>", styles['Title'])
        story.append(title)
        story.append(Spacer(1, 20))
        
        # Content
        for para in opinion_content.split('\n\n'):
            if para.strip():
                story.append(Paragraph(para, styles['BodyText']))
                story.append(Spacer(1, 12))
        
        doc.build(story)
        
        # Update meta
        self._update_meta(client_id, opinion_id, {
            "has_opinion": True,
            "status": "completed",
            "completed_at": datetime.utcnow().isoformat()
        })
        
        logger.info(f"Saved opinion PDF: {opinion_path}")
        return str(opinion_path)
    
    def list_opinion_folders(self, client_id: str) -> List[Dict]:
        """
        List all opinion folders for a client
        Returns sorted by date (newest first)
        """
        opinions_dir = self.workspace_dir / f"clients/{client_id}/opinions"
        
        if not opinions_dir.exists():
            return []
        
        folders = []
        
        for opinion_folder in opinions_dir.iterdir():
            if opinion_folder.is_dir():
                meta_path = opinion_folder / "meta.json"
                
                if meta_path.exists():
                    try:
                        with open(meta_path, 'r') as f:
                            meta = json.load(f)
                        
                        folders.append({
                            "opinion_id": opinion_folder.name,
                            "created_at": meta.get("created_at"),
                            "status": meta.get("status", "unknown"),
                            "confidence_score": meta.get("confidence_score", 0),
                            "has_opinion": meta.get("has_opinion", False),
                            "folder_path": str(opinion_folder)
                        })
                    except Exception as e:
                        logger.error(f"Failed to read meta for {opinion_folder}: {e}")
        
        # Sort by date (newest first)
        folders.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        
        return folders
    
    def get_opinion_meta(self, client_id: str, opinion_id: str) -> Optional[Dict]:
        """Get meta.json for an opinion folder"""
        meta_path = self.workspace_dir / f"clients/{client_id}/opinions/{opinion_id}/meta.json"
        
        if not meta_path.exists():
            return None
        
        try:
            with open(meta_path, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to read meta: {e}")
            return None
    
    def _update_meta(self, client_id: str, opinion_id: str, updates: Dict):
        """Update meta.json with new fields"""
        meta_path = self.workspace_dir / f"clients/{client_id}/opinions/{opinion_id}/meta.json"
        
        if meta_path.exists():
            with open(meta_path, 'r') as f:
                meta = json.load(f)
        else:
            meta = {}
        
        meta.update(updates)
        meta["last_updated"] = datetime.utcnow().isoformat()
        
        with open(meta_path, 'w') as f:
            json.dump(meta, f, indent=2)


# Singleton
_opinion_folder_manager = None

def get_opinion_folder_manager() -> OpinionFolderManager:
    """Get singleton instance"""
    global _opinion_folder_manager
    if _opinion_folder_manager is None:
        _opinion_folder_manager = OpinionFolderManager()
    return _opinion_folder_manager




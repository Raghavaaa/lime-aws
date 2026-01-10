"""
Property Folder Manager
Creates Windows Explorer style folders for each property
Folder named after first uploaded document
"""

import json
import logging
import shutil
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)


class PropertyFolderManager:
    """Manages property opinion folders - one folder per property"""
    
    def __init__(self, workspace_dir: str = "./workspace"):
        self.workspace_dir = Path(workspace_dir)
    
    def create_property_folder(self, client_id: str, client_name: str, 
                               document_name: str) -> Dict:
        """
        Create new property folder named after document
        e.g., "Sale_Deed_Siddapura" or "Property_Document_123"
        """
        # Clean document name for folder
        folder_name = document_name.replace('.pdf', '').replace('.', '_')
        folder_name = folder_name.replace(' ', '_')[:50]  # Limit length
        
        # Add timestamp for uniqueness
        timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
        folder_name = f"{folder_name}_{timestamp}"
        
        # Create folder path
        client_folder = self.workspace_dir / f"clients/{client_id}"
        property_folder = client_folder / f"properties/{folder_name}"
        
        # Create folder structure
        property_folder.mkdir(parents=True, exist_ok=True)
        (property_folder / "additional_documents").mkdir(exist_ok=True)
        
        # Create meta.json
        meta = {
            "folder_name": folder_name,
            "client_id": client_id,
            "client_name": client_name,
            "created_at": datetime.utcnow().isoformat(),
            "status": "processing",
            "has_uploaded_pdf": False,
            "has_opinion_pdf": False,
            "additional_documents": [],
            "document_count": 0
        }
        
        meta_path = property_folder / "meta.json"
        with open(meta_path, 'w') as f:
            json.dump(meta, f, indent=2)
        
        logger.info(f"Created property folder: {folder_name}")
        
        return {
            "folder_name": folder_name,
            "folder_path": str(property_folder),
            "status": "processing"
        }
    
    def save_uploaded_pdf(self, client_id: str, folder_name: str,
                         file_path: str, original_filename: str) -> str:
        """Save uploaded PDF with original name preserved"""
        property_folder = self.workspace_dir / f"clients/{client_id}/properties/{folder_name}"
        target_path = property_folder / original_filename
        
        shutil.copy2(file_path, target_path)
        
        # Update meta
        self._update_meta(client_id, folder_name, {
            "has_uploaded_pdf": True,
            "original_filename": original_filename,
            "uploaded_at": datetime.utcnow().isoformat()
        })
        
        logger.info(f"Saved uploaded PDF: {target_path}")
        return str(target_path)
    
    def save_opinion_pdf(self, client_id: str, folder_name: str,
                        opinion_content: str) -> str:
        """Save generated opinion PDF"""
        property_folder = self.workspace_dir / f"clients/{client_id}/properties/{folder_name}"
        opinion_path = property_folder / "Property_Opinion.pdf"
        
        # Generate PDF
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
        
        doc = SimpleDocTemplate(str(opinion_path), pagesize=letter)
        styles = getSampleStyleSheet()
        story = []
        
        title = Paragraph("<b>PROPERTY LEGAL OPINION</b>", styles['Title'])
        story.append(title)
        story.append(Spacer(1, 20))
        
        for para in opinion_content.split('\n\n'):
            if para.strip():
                story.append(Paragraph(para, styles['BodyText']))
                story.append(Spacer(1, 12))
        
        doc.build(story)
        
        # Update meta
        self._update_meta(client_id, folder_name, {
            "has_opinion_pdf": True,
            "opinion_generated_at": datetime.utcnow().isoformat(),
            "status": "completed"
        })
        
        logger.info(f"Saved opinion PDF: {opinion_path}")
        return str(opinion_path)
    
    def add_additional_document(self, client_id: str, folder_name: str,
                               file_path: str, filename: str) -> str:
        """Add additional document to existing property folder"""
        additional_folder = self.workspace_dir / f"clients/{client_id}/properties/{folder_name}/additional_documents"
        target_path = additional_folder / filename
        
        shutil.copy2(file_path, target_path)
        
        # Update meta
        meta = self.get_folder_meta(client_id, folder_name)
        if meta:
            additional_docs = meta.get("additional_documents", [])
            additional_docs.append({
                "filename": filename,
                "added_at": datetime.utcnow().isoformat()
            })
            self._update_meta(client_id, folder_name, {
                "additional_documents": additional_docs,
                "document_count": len(additional_docs) + 1
            })
        
        logger.info(f"Added additional document: {filename}")
        return str(target_path)
    
    def list_property_folders(self, client_id: str) -> List[Dict]:
        """List all property folders for a client"""
        properties_dir = self.workspace_dir / f"clients/{client_id}/properties"
        
        if not properties_dir.exists():
            return []
        
        folders = []
        
        for folder in properties_dir.iterdir():
            if folder.is_dir():
                meta_path = folder / "meta.json"
                
                if meta_path.exists():
                    try:
                        with open(meta_path, 'r') as f:
                            meta = json.load(f)
                        
                        # List files in folder
                        files = []
                        for file in folder.glob("*.pdf"):
                            if file.name != "Property_Opinion.pdf":
                                files.append({
                                    "name": file.name,
                                    "size": file.stat().st_size,
                                    "type": "uploaded"
                                })
                        
                        if (folder / "Property_Opinion.pdf").exists():
                            files.append({
                                "name": "Property_Opinion.pdf",
                                "size": (folder / "Property_Opinion.pdf").stat().st_size,
                                "type": "opinion"
                            })
                        
                        # Additional documents
                        additional_folder = folder / "additional_documents"
                        if additional_folder.exists():
                            for file in additional_folder.glob("*"):
                                files.append({
                                    "name": file.name,
                                    "size": file.stat().st_size,
                                    "type": "additional"
                                })
                        
                        folders.append({
                            "folder_name": folder.name,
                            "display_name": folder.name.rsplit('_', 2)[0].replace('_', ' '),
                            "created_at": meta.get("created_at"),
                            "status": meta.get("status"),
                            "files": files,
                            "file_count": len(files)
                        })
                    except Exception as e:
                        logger.error(f"Failed to read folder {folder}: {e}")
        
        folders.sort(key=lambda x: x.get("created_at", ""), reverse=True)
        return folders
    
    def get_folder_meta(self, client_id: str, folder_name: str) -> Optional[Dict]:
        """Get meta.json for a property folder"""
        meta_path = self.workspace_dir / f"clients/{client_id}/properties/{folder_name}/meta.json"
        
        if not meta_path.exists():
            return None
        
        try:
            with open(meta_path, 'r') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to read meta: {e}")
            return None
    
    def _update_meta(self, client_id: str, folder_name: str, updates: Dict):
        """Update meta.json"""
        meta_path = self.workspace_dir / f"clients/{client_id}/properties/{folder_name}/meta.json"
        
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
_property_folder_manager = None

def get_property_folder_manager() -> PropertyFolderManager:
    """Get singleton instance"""
    global _property_folder_manager
    if _property_folder_manager is None:
        _property_folder_manager = PropertyFolderManager()
    return _property_folder_manager




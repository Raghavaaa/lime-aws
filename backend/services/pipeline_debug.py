"""
Pipeline Debug - Save text output at each stage
Folder: /backend/pipeline_debug/
"""
import os
from datetime import datetime
from pathlib import Path

DEBUG_FOLDER = Path(__file__).parent.parent / "pipeline_debug"

def ensure_folder():
    """Ensure debug folder exists"""
    DEBUG_FOLDER.mkdir(parents=True, exist_ok=True)

def save_stage_output(
    session_id: str,
    stage_name: str,
    tool_name: str,
    content: str,
    metadata: dict = None
):
    """
    Save stage output to a text file.

    Args:
        session_id: Unique ID for this pipeline run (e.g., draft_id)
        stage_name: Name of the stage (e.g., "01_ocr_extraction")
        tool_name: Tool/process used (e.g., "OCR_PyMuPDF")
        content: The text content to save
        metadata: Optional dict with extra info
    """
    ensure_folder()

    # Create session subfolder
    session_folder = DEBUG_FOLDER / session_id
    session_folder.mkdir(parents=True, exist_ok=True)

    # Generate filename with timestamp
    timestamp = datetime.now().strftime("%H%M%S")
    filename = f"{stage_name}_{timestamp}.txt"
    filepath = session_folder / filename

    # Build content with header
    output_lines = [
        "=" * 80,
        f"STAGE: {stage_name}",
        f"TOOL/PROCESS: {tool_name}",
        f"TIMESTAMP: {datetime.now().isoformat()}",
        f"SESSION: {session_id}",
        "=" * 80,
        ""
    ]

    if metadata:
        output_lines.append("METADATA:")
        for key, value in metadata.items():
            output_lines.append(f"  {key}: {value}")
        output_lines.append("")

    output_lines.append("CONTENT:")
    output_lines.append("-" * 80)
    output_lines.append(content)
    output_lines.append("-" * 80)
    output_lines.append(f"\nCharacters: {len(content)}")
    output_lines.append(f"Words: {len(content.split())}")

    # Write file
    with open(filepath, "w", encoding="utf-8") as f:
        f.write("\n".join(output_lines))

    return str(filepath)


def get_session_files(session_id: str) -> list:
    """Get all debug files for a session"""
    session_folder = DEBUG_FOLDER / session_id
    if not session_folder.exists():
        return []

    files = []
    for f in sorted(session_folder.glob("*.txt")):
        files.append({
            "filename": f.name,
            "path": str(f),
            "size": f.stat().st_size,
            "modified": datetime.fromtimestamp(f.stat().st_mtime).isoformat()
        })
    return files


def read_session_file(session_id: str, filename: str) -> str:
    """Read a specific debug file"""
    filepath = DEBUG_FOLDER / session_id / filename
    if filepath.exists():
        with open(filepath, "r", encoding="utf-8") as f:
            return f.read()
    return ""


def list_all_sessions() -> list:
    """List all debug sessions"""
    ensure_folder()
    sessions = []
    for d in DEBUG_FOLDER.iterdir():
        if d.is_dir():
            files = list(d.glob("*.txt"))
            sessions.append({
                "session_id": d.name,
                "file_count": len(files),
                "created": datetime.fromtimestamp(d.stat().st_mtime).isoformat()
            })
    return sorted(sessions, key=lambda x: x["created"], reverse=True)


def clear_session(session_id: str):
    """Clear all files for a session"""
    import shutil
    session_folder = DEBUG_FOLDER / session_id
    if session_folder.exists():
        shutil.rmtree(session_folder)

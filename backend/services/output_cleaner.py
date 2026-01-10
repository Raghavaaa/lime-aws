"""
Output Cleaner - Strip problematic template formats from AI outputs.

This module removes the structured template format (RESEARCH OPINION, PROCEDURAL ARCHITECTURE, etc.)
that was added by mistake and returns clean prose.
"""

import re


def strip_template_format(content: str) -> str:
    """
    Strip the problematic template format (RESEARCH OPINION, PROCEDURAL ARCHITECTURE, etc.)
    and return clean prose without the structured headers.

    Args:
        content: The raw output from the AI model

    Returns:
        Cleaned content without the template headers
    """
    if not content:
        return content

    # Patterns to remove - the problematic template headers
    patterns_to_remove = [
        # Bold markdown headers with numbers
        r'\*\*RESEARCH OPINION\*\*\s*',
        r'\*\*\d+\.\s*PROCEDURAL ARCHITECTURE\*\*\s*',
        r'\*\*\d+\.\s*SUBSTANTIVE LEGAL FRAMEWORK\*\*\s*',
        r'\*\*\d+\.\s*HINGE ISSUE ANALYSIS\*\*\s*',
        r'\*\*\d+\.\s*STRATEGIC PATHWAY RECOMMENDATION\*\*\s*',
        r'\*\*\d+\.\s*IMMEDIATE ACTION ITEMS\*\*\s*',
        r'\*\*\d+\.\s*RISK ASSESSMENT\*\*\s*',
        r'\*\*\d+\.\s*CONCLUSION\*\*\s*',
        r'\*\*\d+\.\s*LEGAL ANALYSIS\*\*\s*',
        r'\*\*\d+\.\s*KEY ISSUES\*\*\s*',
        r'\*\*\d+\.\s*RECOMMENDATIONS\*\*\s*',

        # Bold markdown headers without numbers
        r'\*\*PROCEDURAL ARCHITECTURE\*\*\s*',
        r'\*\*SUBSTANTIVE LEGAL FRAMEWORK\*\*\s*',
        r'\*\*HINGE ISSUE ANALYSIS\*\*\s*',
        r'\*\*STRATEGIC PATHWAY RECOMMENDATION\*\*\s*',
        r'\*\*IMMEDIATE ACTION ITEMS\*\*\s*',
        r'\*\*RISK ASSESSMENT\*\*\s*',

        # Markdown hash headers
        r'^#+\s*RESEARCH OPINION\s*\n',
        r'^#+\s*\d*\.?\s*PROCEDURAL ARCHITECTURE\s*\n',
        r'^#+\s*\d*\.?\s*SUBSTANTIVE LEGAL FRAMEWORK\s*\n',
        r'^#+\s*\d*\.?\s*HINGE ISSUE ANALYSIS\s*\n',
        r'^#+\s*\d*\.?\s*STRATEGIC PATHWAY RECOMMENDATION\s*\n',
        r'^#+\s*\d*\.?\s*IMMEDIATE ACTION ITEMS\s*\n',
        r'^#+\s*\d*\.?\s*RISK ASSESSMENT\s*\n',
        r'^#+\s*\d*\.?\s*CONCLUSION\s*\n',

        # Plain text headers (in case no markdown)
        r'^RESEARCH OPINION\s*\n',
        r'^\d+\.\s*PROCEDURAL ARCHITECTURE\s*\n',
        r'^\d+\.\s*SUBSTANTIVE LEGAL FRAMEWORK\s*\n',
        r'^\d+\.\s*HINGE ISSUE ANALYSIS\s*\n',
        r'^\d+\.\s*STRATEGIC PATHWAY RECOMMENDATION\s*\n',
    ]

    cleaned = content
    for pattern in patterns_to_remove:
        cleaned = re.sub(pattern, '', cleaned, flags=re.MULTILINE | re.IGNORECASE)

    # Clean up excessive newlines (more than 2 consecutive)
    cleaned = re.sub(r'\n{3,}', '\n\n', cleaned)

    # Remove leading/trailing whitespace
    cleaned = cleaned.strip()

    return cleaned


def clean_ai_output(content: str) -> str:
    """
    Alias for strip_template_format for backward compatibility.
    """
    return strip_template_format(content)

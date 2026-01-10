"""
Enhanced Date Extractor for Property Documents
Extracts ALL dates and events like: registration, payments, tax, etc.
"""
import re
from datetime import datetime
from typing import List, Dict, Tuple

class EnhancedDateExtractor:
    """Extract comprehensive dates and events from property documents"""
    
    def extract_all_dates_and_events(self, text: str) -> List[Dict[str, str]]:
        """
        Extract ALL dates with associated events and sources
        
        Returns format like:
        [
            {
                "date": "05-01-2001",
                "event": "Part-consideration recorded against Document No. 88340 (Rs. 25,000)",
                "source": "Consideration breakdown within registered instrument"
            },
            ...
        ]
        """
        events = []
        
        # Pattern 1: Find all dates in DD-MM-YYYY or DD/MM/YYYY format
        date_patterns = [
            r'(\d{2}[-/]\d{2}[-/]\d{4})',  # DD-MM-YYYY or DD/MM/YYYY
            r'(\d{2}\s+\w+\s+\d{4})',       # DD Month YYYY
            r'(\d{4}[-/]\d{2}[-/]\d{2})'    # YYYY-MM-DD
        ]
        
        for pattern in date_patterns:
            matches = re.finditer(pattern, text)
            for match in matches:
                date_str = match.group(1)
                context = self._get_context_around_date(text, match.start(), match.end())
                event = self._extract_event_from_context(context)
                source = self._extract_source_from_context(context)
                
                events.append({
                    "date": self._normalize_date(date_str),
                    "event": event,
                    "source": source,
                    "raw_context": context[:200]
                })
        
        # Pattern 2: Specific event patterns
        events.extend(self._extract_registration_events(text))
        events.extend(self._extract_payment_events(text))
        events.extend(self._extract_tax_events(text))
        events.extend(self._extract_document_events(text))
        
        # Sort by date
        events = self._sort_and_deduplicate(events)
        
        return events
    
    def _get_context_around_date(self, text: str, start: int, end: int, window: int = 150) -> str:
        """Get text context around a date"""
        context_start = max(0, start - window)
        context_end = min(len(text), end + window)
        return text[context_start:context_end]
    
    def _extract_event_from_context(self, context: str) -> str:
        """Extract event description from context"""
        # Look for keywords
        event_keywords = [
            r'deed\s+(?:executed|registered)',
            r'consideration\s+(?:recorded|paid)',
            r'registration\s+fees?',
            r'tax\s+(?:paid|arrears)',
            r'document\s+no\.?\s*\d+',
            r'khata\s+transfer',
            r'DC\s+conversion',
            r'death\s+(?:certificate|registration)',
            r'affidavit\s+(?:affirmed|signed)',
            r'attestation',
            r'payment\s+via\s+challan'
        ]
        
        for keyword_pattern in event_keywords:
            match = re.search(keyword_pattern, context, re.IGNORECASE)
            if match:
                # Extract sentence containing the event
                sentence = self._extract_sentence(context, match.start())
                return sentence
        
        # Default: return first meaningful part
        return context[:100].strip()
    
    def _extract_source_from_context(self, context: str) -> str:
        """Extract source document from context"""
        source_patterns = [
            r'(?:document|doc)\s+no\.?\s*(\d+)',
            r'(?:book|register)\s+(\d+)',
            r'(?:SRO|sub-registrar)\s+(\w+)',
            r'(?:certificate|receipt)\s+no\.?\s*(\w+)',
            r'BBMP',
            r'Registration\s+(?:metadata|endorsement)',
            r'Fee\s+(?:endorsement|schedule)',
            r'Tax\s+receipt'
        ]
        
        for pattern in source_patterns:
            match = re.search(pattern, context, re.IGNORECASE)
            if match:
                return match.group(0)
        
        return "Property document"
    
    def _extract_registration_events(self, text: str) -> List[Dict]:
        """Extract registration-specific events"""
        events = []
        
        # Registration date with document number
        reg_pattern = r'(?:registered|registration).*?(?:on|dated?)\s*(\d{2}[-/]\d{2}[-/]\d{4}).*?(?:document|doc)?\s*(?:no\.?)?\s*(\d+)?'
        matches = re.finditer(reg_pattern, text, re.IGNORECASE)
        
        for match in matches:
            events.append({
                "date": self._normalize_date(match.group(1)),
                "event": f"Deed registered (Document No. {match.group(2) if match.group(2) else 'N/A'})",
                "source": "Registration endorsement"
            })
        
        return events
    
    def _extract_payment_events(self, text: str) -> List[Dict]:
        """Extract payment/consideration events"""
        events = []
        
        # Payment with amount and date
        payment_pattern = r'(?:Rs\.?|INR)\s*([\d,]+).*?(?:dated?|on)\s*(\d{2}[-/]\d{2}[-/]\d{4})'
        matches = re.finditer(payment_pattern, text, re.IGNORECASE)
        
        for match in matches:
            amount = match.group(1)
            date = match.group(2)
            events.append({
                "date": self._normalize_date(date),
                "event": f"Payment recorded (Rs. {amount})",
                "source": "Payment ledger"
            })
        
        return events
    
    def _extract_tax_events(self, text: str) -> List[Dict]:
        """Extract tax payment events"""
        events = []
        
        # Tax payment pattern
        tax_pattern = r'(?:tax|property\s+tax).*?(?:paid|payment).*?(\d{2}[-/]\d{2}[-/]\d{4}).*?(?:Rs\.?|INR)\s*([\d,]+)?'
        matches = re.finditer(tax_pattern, text, re.IGNORECASE)
        
        for match in matches:
            date = match.group(1)
            amount = match.group(2) if match.group(2) else "N/A"
            events.append({
                "date": self._normalize_date(date),
                "event": f"Property tax paid (Rs. {amount})",
                "source": "Tax receipt"
            })
        
        return events
    
    def _extract_document_events(self, text: str) -> List[Dict]:
        """Extract document-specific events"""
        events = []
        
        # Death certificate
        death_pattern = r'death.*?(\d{2}[-/]\d{2}[-/]\d{4})'
        matches = re.finditer(death_pattern, text, re.IGNORECASE)
        for match in matches:
            events.append({
                "date": self._normalize_date(match.group(1)),
                "event": "Death certificate issued/registered",
                "source": "Death certificate"
            })
        
        # Affidavit
        affidavit_pattern = r'affidavit.*?(?:dated?|on)\s*(\d{2}[-/]\d{2}[-/]\d{4})'
        matches = re.finditer(affidavit_pattern, text, re.IGNORECASE)
        for match in matches:
            events.append({
                "date": self._normalize_date(match.group(1)),
                "event": "Affidavit affirmed",
                "source": "Affidavit on e-Stamp"
            })
        
        return events
    
    def _normalize_date(self, date_str: str) -> str:
        """Convert date to DD-MM-YYYY format"""
        # Handle different formats
        for fmt in ['%d-%m-%Y', '%d/%m/%Y', '%Y-%m-%d', '%d %B %Y', '%d %b %Y']:
            try:
                dt = datetime.strptime(date_str.strip(), fmt)
                return dt.strftime('%d-%m-%Y')
            except:
                continue
        return date_str
    
    def _extract_sentence(self, text: str, position: int) -> str:
        """Extract sentence containing position"""
        # Find sentence boundaries
        start = text.rfind('.', 0, position) + 1
        end = text.find('.', position)
        if end == -1:
            end = len(text)
        return text[start:end].strip()
    
    def _sort_and_deduplicate(self, events: List[Dict]) -> List[Dict]:
        """Sort by date and remove duplicates"""
        # Remove duplicates
        seen = set()
        unique_events = []
        
        for event in events:
            key = f"{event['date']}_{event['event'][:50]}"
            if key not in seen:
                seen.add(key)
                unique_events.append(event)
        
        # Sort by date
        def parse_date_for_sort(date_str):
            try:
                return datetime.strptime(date_str, '%d-%m-%Y')
            except:
                return datetime.min
        
        unique_events.sort(key=lambda x: parse_date_for_sort(x['date']))
        
        return unique_events

<<<<<<< HEAD
=======

>>>>>>> 6debb7e (Update: Ports 1001/2001, AWS deployment config, and all latest changes - 2025-12-06 16:36:42)

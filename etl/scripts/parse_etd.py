#!/usr/bin/env python3
"""
Transform an ETD XML file into a minimal JSON containing only:
- RduPrdId (distinct product IDs)
- RduSecId (distinct security/contract IDs)
"""

import sys
import json
import xml.etree.ElementTree as ET
from pathlib import Path

# --------- Default Config ---------
BASE_DIR = Path("/workspace/etl")
INPUT_XML = BASE_DIR / "input" / "etd.xml"
OUT_DIR   = BASE_DIR / "output"

# Ensure output directories exist
OUT_DIR.mkdir(parents=True, exist_ok=True)


def extract_ids(xml_text: str):
    
    """
    Extract RduPrdId and RduSecId values, deduplicated and order-preserving.

    Parameters
    ----------
    xml_text : str
        The raw XML content as a UTF-8 string.

    Returns
    -------
    dict
        {
          "RduPrdId": [<distinct product ids in first-seen order>],
          "RduSecId": [<distinct security ids in first-seen order>]
        }
    """
    # Parse the XML string into an ElementTree root element
    root = ET.fromstring(xml_text)

    # Helper function to collect values for a given tag name, deduplicated
    # IMPORTANT: This matches e.tag == tag_name exactly.
    def collect_values(root_elem, tag_name):
        values = []
        for e in root_elem.iter():
            # isinstance check if tag name is a String
            if isinstance(e.tag, str) and e.tag == tag_name:
                if e.text:
                    values.append(e.text.strip())

        # Deduplicate preserving order
        seen = set()
        unique = []
        for v in values:
            if v not in seen:
                unique.append(v)
                seen.add(v)
        return unique

    # Return a JSON-ready dict with the two lists of IDs
    return {
        "RduPrdId": collect_values(root, "RduPrdId"),
        "RduSecId": collect_values(root, "RduSecId"),
    }


def main():
    # Always read from default INPUT_XML
    if not INPUT_XML.exists():
        print(f"ERROR: Input file not found: {INPUT_XML}", file=sys.stderr)
        sys.exit(1)

    # Read the entire XML file as UTF-8 text
    xml_text = INPUT_XML.read_text(encoding="utf-8")

    # Extract IDs and then add summary counts
    result = extract_ids(xml_text)
    result["RduPrdId_count"] = len(result["RduPrdId"])
    result["RduSecId_count"] = len(result["RduSecId"])

    # Always write to default output
    out_path = OUT_DIR / "ids.json"
    out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False))

    print(f"✔ Output written to: {out_path}")


if __name__ == "__main__":
    main()

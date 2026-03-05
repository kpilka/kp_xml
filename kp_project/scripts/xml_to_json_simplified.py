# This script extracts a simplified JSON structure from the original XML, 
# list of products 
# list of tradelines (keeps duplicates, allows null IDs)
#  It keeps only a few key fields.

#!/usr/bin/env python3
import json
from pathlib import Path
from typing import Optional, Dict, Any, List
# Should be repaced with parsing
from lxml import etree

INPUT_XML = "/workspace/kp_project/input/etd.xml"
OUTPUT_JSON = "/workspace/kp_project/output/etd.json"


def extract(xml_path: str) -> Dict[str, Any]:
    root = etree.parse(xml_path, etree.XMLParser(huge_tree=True)).getroot()

    # Helper: extracts the first text value from an XML path and returns a clean string or None if the value isn’t usable.
    def text_first(el, xpath_expr: str) -> Optional[str]:
        if el is None:
            return None
        nodes = el.xpath(xpath_expr)
        if not nodes:
            return None
        t = nodes[0].text
        if t is None:
            return None
        t = t.strip()
        return t if t else None

    # ---------- products (unique) ----------
    products_by_id: Dict[str, Any] = {}
    for prod in root.xpath('.//*[local-name()="Product"]'):
        rdu_prdid = text_first(prod, './*[local-name()="Ids"]/*[local-name()="RduPrdId"][1]')
        if not rdu_prdid:
            continue
        
        # Children of Product
        prod_basics = prod.xpath('./*[local-name()="Basics"][1]')
        prod_basics = prod_basics[0] if prod_basics else None

        prod_name = (
            text_first(prod_basics, './/*[local-name()="Name"][1]')
        )
        prod_actflg = (
            text_first(prod_basics, './/*[local-name()="ActFl"][1]')
        )
        prod_prdtp = text_first(prod_basics, './/*[local-name()="PrdTp"][1]')

        products_by_id[rdu_prdid] = {
            "RduPrdId": rdu_prdid,
            "Basics": {"name": prod_name, "ActFlg": prod_actflg, "PrdTp": prod_prdtp},
        }

    # ---------- tradelines (keep duplicates + keep null ids) ----------
    tradelines: List[Dict[str, Any]] = []

    tl_nodes = root.xpath('.//*[local-name()="TradeLine"]')
    for tl in tl_nodes:
        rdu_secid = text_first(tl, './*[local-name()="Ids"]/*[local-name()="RduSecId"][1]')

        prod_el = tl.xpath('ancestor::*[local-name()="Product"][1]')
        prod_el = prod_el[0] if prod_el else None
        rdu_prdid = text_first(prod_el, './*[local-name()="Ids"]/*[local-name()="RduPrdId"][1]')

        tl_basics = tl.xpath('./*[local-name()="Basics"][1]')
        tl_basics = tl_basics[0] if tl_basics else None
        exchcd = text_first(tl_basics, './*[local-name()="ExchCd"][1]')
        segtp = text_first(tl_basics, './*[local-name()="SegTp"][1]')

        tradelines.append({
            "RduSecId": rdu_secid,
            "RduPrdId": rdu_prdid,
            "TradeLine": {"ExchCd": exchcd, "SegTp": segtp},
        })

    return {"products": list(products_by_id.values()), "contracts": tradelines}


def main():
    data = extract(INPUT_XML)
    Path(OUTPUT_JSON).parent.mkdir(parents=True, exist_ok=True)

    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print(f"Wrote {len(data['products'])} unique products and {len(data['contracts'])} tradelines")
    print(f"Output: {OUTPUT_JSON}")


if __name__ == "__main__":
    main()
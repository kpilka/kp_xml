#!/usr/bin/env python
# -*- coding: utf-8 -*-

"""
Streaming transformer: etd.xml → NDJSON (gzipped)
Normalizes to three datasets: products, contracts, trade_lines.

Input:
  etl/input/etd.xml

Output:
  etl/output/products/ingestion_date=YYYY-MM-DD/source_file=etd.xml/part-*.jsonl.gz
  etl/output/contracts/ingestion_date=YYYY-MM-DD/source_file=etd.xml/part-*.jsonl.gz
  etl/output/trade_lines/ingestion_date=YYYY-MM-DD/source_file=etd.xml/part-*.jsonl.gz

Tune FLUSH_* constants to control memory and output file sizes.

Logging:
  - Console + rotating file: etl/output/logs/parse_etd.log (5 files × 5MB)
  - Use --log-level INFO|DEBUG|WARNING|ERROR|CRITICAL
"""

import os
import sys
import gzip
import time
import json
import hashlib
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Iterable, Tuple, List, Optional
import argparse

from lxml import etree

# --------- Default Config ---------
BASE_DIR = Path("/workspace/etl")
INPUT_XML = BASE_DIR / "input" / "etd.xml"
OUT_DIR   = BASE_DIR / "output"
LOG_DIR   = OUT_DIR / "logs"


# Flush thresholds (buffer sizes before writing)
FLUSH_PRODUCTS  = 5_000
FLUSH_CONTRACTS = 20_000
FLUSH_TLINES    = 50_000

# Progress logging cadence (log every N products processed)
PROGRESS_EVERY = 5_000
# --------------------------


# -------- Logging setup --------
def setup_logging(level: str = "INFO") -> logging.Logger:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("etl.parse_etd")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    # Prevent duplicate handlers if main() is reinvoked in tests
    logger.handlers.clear()

    fmt = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    )

    # Console handler
    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(getattr(logging, level.upper(), logging.INFO))
    ch.setFormatter(fmt)
    logger.addHandler(ch)

    # Rotating file handler
    fh = RotatingFileHandler(LOG_DIR / "parse_etd.log", maxBytes=5_000_000, backupCount=5)
    fh.setLevel(getattr(logging, level.upper(), logging.INFO))
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    return logger

logger = setup_logging()
# --------------------------------


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

def today_ymd() -> str:
    return time.strftime("%Y-%m-%d", time.gmtime())

def jhash(obj: dict) -> str:
    try:
        import orjson  # faster if available
        payload = orjson.dumps(obj, option=orjson.OPT_SORT_KEYS)
    except Exception:
        payload = json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()

def text(elem: etree._Element, relpath: str, default: Optional[str] = None) -> Optional[str]:
    node = elem.find(relpath)
    return node.text.strip() if (node is not None and node.text) else default


def iter_products(input_xml: Path, product_tag: str = "Product") -> Iterable[etree._Element]:
    """
    Stream <Product> elements, one at a time, with constant memory.
    """
    logger.info(f"Begin streaming XML: {input_xml}")
    context = etree.iterparse(
        str(input_xml),
        # You only want a callback when the parser reaches the end of an element.
        events=("end",),
        tag=product_tag,
        # TRUE = Forgiving with malformed XML. Instead of raising immediately, it tries to continue
        # If data quality is critical, consider leaving recover=False for strictness and fail fast
        recover=True,
        huge_tree=True,
    )
    for _event, elem in context:
        yield elem
        # Free memory aggressively
        elem.clear()
        # remove previous siblings to avoid tail growth
        while elem.getprevious() is not None:
            del elem.getparent()[0]


def extract_from_product(prod_elem: etree._Element, source_file: str) -> Tuple[dict, List[dict], List[dict]]:
    """
    Maps:
      product_id  <- Product/Ids/RduPrdId
      contracts   <- Product/Contracts/Contract[*]
      trade_lines <- Contract/TradeLines/TradeLine[*] with rdu_sec_id
    """
    # ---- Product ----
    product_id = text(prod_elem, "Ids/RduPrdId") or text(prod_elem, "RduPrdId")
    if not product_id:
        # Derive a stable surrogate if missing
        product_id = jhash({"hint": "product", "t": now_iso()})[:20]
        logger.warning("Missing RduPrdId; generated surrogate product_id=%s", product_id)

    product_row = {
        "product_id": product_id,
        "_lineage": {
            "source_file": source_file,
            "extracted_at": now_iso(),
        }
    }
    product_row["_lineage"]["record_hash"] = jhash(product_row)

    # ---- Contracts ----
    contracts_parent = prod_elem.find("Contracts")
    contract_rows: List[dict] = []
    trade_line_rows: List[dict] = []

    if contracts_parent is not None:
        for ci, c in enumerate(contracts_parent.iterfind("Contract")):
            # No ContractId in your snippet → synthesize a stable ID
            contract_id = text(c, "Ids/ContractId") or f"{product_id}-{ci+1}"

            c_row = {
                "product_id": product_id,
                "contract_id": contract_id,
                "_lineage": {
                    "source_file": source_file,
                    "extracted_at": now_iso(),
                }
            }
            c_row["_lineage"]["record_hash"] = jhash(c_row)
            contract_rows.append(c_row)

            # ---- TradeLines ----
            tl_parent = c.find("TradeLines")
            if tl_parent is not None:
                for ti, tl in enumerate(tl_parent.iterfind("TradeLine")):
                    rdu_sec_id = text(tl, "Ids/RduSecId") or text(tl, "RduSecId")
                    if not rdu_sec_id:
                        logger.debug(
                            "TradeLine without RduSecId (product_id=%s, contract_id=%s, seq=%s)",
                            product_id, contract_id, ti + 1
                        )
                    tl_row = {
                        "product_id": product_id,
                        "contract_id": contract_id,
                        "trade_line_seq": ti + 1,
                        "rdu_sec_id": rdu_sec_id,
                        "_lineage": {
                            "source_file": source_file,
                            "extracted_at": now_iso(),
                        }
                    }
                    tl_row["_lineage"]["record_hash"] = jhash(tl_row)
                    trade_line_rows.append(tl_row)

    return product_row, contract_rows, trade_line_rows


# -------- Writers --------
def ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

def write_ndjson_gz(path: Path, rows: List[dict]) -> None:
    if not rows:
        return
    ensure_parent(path)
    with gzip.open(path, "at", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    logger.info("Wrote %s rows → %s", len(rows), path)


# -------- Utilities for part file naming --------
def dataset_base(out_dir: Path, dataset: str, ingestion_date: str, source_file: str) -> Path:
    # Folder layout:
    #   out_dir/dataset/ingestion_date=YYYY-MM-DD/source_file=<file.name>/
    return (
        out_dir
        / dataset
        / f"ingestion_date={ingestion_date}"
        / f"source_file={source_file}"
    )

def next_part_path(base_dir: Path, part_counter: int, suffix: str) -> Path:
    """
    part files: part-00000.<suffix>
    """
    return base_dir / f"part-{part_counter:05d}.{suffix}"


# -------- Main --------
def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Stream-parse etd.xml to NDJSON (gz) across products, contracts, trade_lines."
    )
    parser.add_argument("--input", default=str(INPUT_XML), help="Path to input etd.xml")
    parser.add_argument("--out-dir", default=str(OUT_DIR), help="Output base directory (default: etl/output)")
    parser.add_argument("--log-level", default="INFO", help="Log level: DEBUG, INFO, WARNING, ERROR, CRITICAL")
    parser.add_argument("--progress-every", type=int, default=PROGRESS_EVERY, help="Log progress every N products")
    parser.add_argument("--flush-products", type=int, default=FLUSH_PRODUCTS, help="Buffer size for products")
    parser.add_argument("--flush-contracts", type=int, default=FLUSH_CONTRACTS, help="Buffer size for contracts")
    parser.add_argument("--flush-tlines", type=int, default=FLUSH_TLINES, help="Buffer size for trade lines")
    args = parser.parse_args(argv)

    # Reconfigure logging level if needed
    for h in logging.getLogger("etl.parse_etd").handlers:
        h.setLevel(getattr(logging, args.log_level.upper(), logging.INFO))
    logging.getLogger("etl.parse_etd").setLevel(getattr(logging, args.log_level.upper(), logging.INFO))

    input_xml = Path(args.input)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "logs").mkdir(parents=True, exist_ok=True)

    if not input_xml.exists():
        logger.error("Input XML not found: %s", input_xml)
        return 2

    ingestion_date = today_ymd()
    source_file = input_xml.name

    # Prepare dataset directories
    products_base   = dataset_base(out_dir, "products", ingestion_date, source_file)
    contracts_base  = dataset_base(out_dir, "contracts", ingestion_date, source_file)
    tl_base         = dataset_base(out_dir, "trade_lines", ingestion_date, source_file)

    # Part counters (increment each flush)
    part_products = 0
    part_contracts = 0
    part_tl = 0

    # Buffers
    buf_products: List[dict] = []
    buf_contracts: List[dict] = []
    buf_tlines: List[dict] = []

    # Processing
    total_products = 0
    total_contracts = 0
    total_tlines = 0

    logger.info("Starting parse. input=%s out_dir=%s ingestion_date=%s", input_xml, out_dir, ingestion_date)

    for prod in iter_products(input_xml):
        p_row, c_rows, tl_rows = extract_from_product(prod, source_file=source_file)

        buf_products.append(p_row)
        buf_contracts.extend(c_rows)
        buf_tlines.extend(tl_rows)

        total_products += 1
        total_contracts += len(c_rows)
        total_tlines += len(tl_rows)

        # Progress logs
        if args.progress_every and (total_products % args.progress_every == 0):
            logger.info(
                "Progress: products=%d (buf:%d), contracts=%d (buf:%d), trade_lines=%d (buf:%d)",
                total_products, len(buf_products), total_contracts, len(buf_contracts), total_tlines, len(buf_tlines)
            )

        # Flush logic
        if len(buf_products) >= args.flush_products:
            part_path = next_part_path(products_base, part_products, "jsonl.gz")
            write_ndjson_gz(part_path, buf_products)
            buf_products.clear()
            part_products += 1

        if len(buf_contracts) >= args.flush_contracts:
            part_path = next_part_path(contracts_base, part_contracts, "jsonl.gz")
            write_ndjson_gz(part_path, buf_contracts)
            buf_contracts.clear()
            part_contracts += 1

        if len(buf_tlines) >= args.flush_tlines:
            part_path = next_part_path(tl_base, part_tl, "jsonl.gz")
            write_ndjson_gz(part_path, buf_tlines)
            buf_tlines.clear()
            part_tl += 1

    # Final flush
    if buf_products:
        part_path = next_part_path(products_base, part_products, "jsonl.gz")
        write_ndjson_gz(part_path, buf_products)

    if buf_contracts:
        part_path = next_part_path(contracts_base, part_contracts, "jsonl.gz")
        write_ndjson_gz(part_path, buf_contracts)

    if buf_tlines:
        part_path = next_part_path(tl_base, part_tl, "jsonl.gz")
        write_ndjson_gz(part_path, buf_tlines)

    logger.info(
        "Done. products=%d, contracts=%d, trade_lines=%d. Output root: %s",
        total_products, total_contracts, total_tlines, out_dir
    )
    return 0


if __name__ == "__main__":
    # Always show at least one line on stdout
    print(">> parse_etd starting… (logs: etl/output/logs/parse_etd.log)")

    # Ensure output directories exist before logging setup
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "logs").mkdir(parents=True, exist_ok=True)

    # Unbuffer stdout (avoid swallowed output)
    try:
        os.environ.setdefault("PYTHONUNBUFFERED", "1")
        sys.stdout.reconfigure(line_buffering=True)
    except Exception:
        pass

    try:
        sys.exit(main())
    except Exception as e:
        print(f"[FATAL] parse_etd crashed: {e}", file=sys.stderr)
        raise
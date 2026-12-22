"""Read-only retrieval from the single approved public demo section."""
import hashlib
import json
import re
from pathlib import Path

BASE = Path(__file__).resolve().parents[1] / "data/policies"
RAW = "6cc2233d4bcbf30384055bd222628efed7e02424892235dcb1a3d5cf3385d56e"
BODY = "780231f6cfc233c3ad27369ca455b7c5a8990943de50d128798bfabbba35065b"
URL = "https://help.shopify.com/en/manual/payments/chargebacks/chargeback-process"


def search(query, platform):
    if platform != "shopify_payments":
        return []
    manifest = json.loads((BASE / "manifest.json").read_text(encoding="utf8"))
    path = BASE / "imports" / RAW
    doc = json.loads(path.with_suffix(".json").read_text(encoding="utf8"))
    if (manifest.get("limited_excerpts") is not False
            or manifest["documents"] != [{"file": f"imports/{RAW}.txt", "sha256": RAW}]
            or doc["platform"] != platform or doc["url"] != URL
            or doc["section"] != "Product not received / Physical products"
            or doc["source_id"] != "S1" or not doc["attested_complete"]
            or doc["content_sha256"] != RAW or doc["body_sha256"] != BODY
            or hashlib.sha256(path.with_suffix(".txt").read_bytes()).hexdigest() != RAW
            or hashlib.sha256(doc["body"].encode()).hexdigest() != BODY):
        raise ValueError("Unverified demo snapshot")
    tokens = set(re.findall("[a-z]+", query.lower()))
    if not {"physical", "product", "not", "received"} <= tokens:
        return []
    return [dict(source_id="S1", platform=platform, section=doc["section"], url=URL,
                 retrieved_at=doc["retrieved_at"], snapshot_sha256=RAW,
                 chunk_id="S1-" + BODY, text=doc["body"])]

import hashlib
from .core import ROOT

def verified_files(item):
    base = (ROOT / 'data/evidence' / item['case']['case_id']).resolve()
    result = []
    for entry in item['evidence_manifest']:
        path = (ROOT / entry['relative_path']).resolve()
        if base not in path.parents:
            raise ValueError('EVIDENCE_PATH_FORBIDDEN')
        if not path.is_file():
            raise ValueError('EVIDENCE_MISSING')
        content = path.read_bytes()
        if len(content) != entry['size_bytes'] or hashlib.sha256(content).hexdigest() != entry['sha256']:
            raise ValueError('EVIDENCE_HASH_MISMATCH')
        if b'SIMULATED' not in content:
            raise ValueError('SIMULATED_MARKER_MISSING')
        result.append((entry, content))
    return result

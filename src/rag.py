"""Persistent official-rule index; never substitutes handwritten policies."""
import json
import hashlib
import os,subprocess,sys
from .core import ROOT

class IndexUnavailable(RuntimeError):
    pass

def search(query, platform):
    if os.environ.get('DISPUTEPILOT_RAG_WORKER')!='1':
        from .rag_service import query as service_query
        try: return service_query(query,platform)
        except RuntimeError: raise IndexUnavailable('INDEX_UNAVAILABLE') from None
    try:
        import chromadb
        from chromadb.utils.embedding_functions.onnx_mini_lm_l6_v2 import ONNXMiniLM_L6_V2
        ONNXMiniLM_L6_V2.DOWNLOAD_PATH=ROOT/'data/embedding'
        manifest = json.loads((ROOT/'data/policies/manifest.json').read_text())
        for doc in manifest['documents']:
            data=(ROOT/'data/policies'/doc['file']).read_bytes()
            if hashlib.sha256(data).hexdigest()!=doc['sha256']:
                raise IndexUnavailable('INDEX_UNAVAILABLE')
        client=chromadb.PersistentClient(path=str(ROOT/'data/chroma'))
        collection=client.get_collection(manifest['collection'])
        result=collection.query(query_texts=[query],n_results=4,
            where={'$and':[{'platform':platform},{'reason':'product_not_received'},{'product_type':'physical'}]})
        return [dict(metadata,chunk_id=cid,text=text,distance=distance,limited_excerpts=manifest.get('limited_excerpts',False))
                for cid,text,metadata,distance in zip(result['ids'][0],result['documents'][0],result['metadatas'][0],result['distances'][0])]
    except Exception:
        raise IndexUnavailable('INDEX_UNAVAILABLE') from None

"""Fetch allowlisted sources, retain relevant heading sections, build Chroma."""
import datetime, hashlib, json
from urllib.parse import urlparse
import requests
from bs4 import BeautifulSoup
from src.core import ROOT

def ingest(excerpts=False):
    import chromadb
    from chromadb.utils.embedding_functions.onnx_mini_lm_l6_v2 import ONNXMiniLM_L6_V2
    ONNXMiniLM_L6_V2.DOWNLOAD_PATH=ROOT/'data/embedding'
    target=ROOT/'data/policies'; target.mkdir(parents=True,exist_ok=True)
    sources=json.loads((ROOT/'sources.json').read_text(encoding='utf-8'))['sources']
    docs=[]; chunks=[]
    for source in sources:
        if not source['rag_eligible']: continue
        url=source['url']
        if urlparse(url).hostname not in {'help.shopify.com','docs.stripe.com'}: raise ValueError('SOURCE_FORBIDDEN')
        if excerpts:
            sections=json.loads((target/(source['source_id']+'_excerpts.json')).read_text(encoding='utf-8'))
        else:
            sections=fetch_sections(url)
        if not sections: raise RuntimeError('NO_RELEVANT_SECTIONS_'+source['source_id'])
        content=json.dumps(sections,ensure_ascii=False).encode()
        digest=hashlib.sha256(content).hexdigest(); filename=source['source_id']+'_'+digest+'.json'
        (target/filename).write_bytes(content)
        docs.append({'file':filename,'sha256':digest})
        for title,text in sections:
            words=text.split()
            for start in range(0,len(words),450):
                chunk=' '.join(words[start:start+500])
                cid=source['source_id']+'-'+hashlib.sha256((title+chunk).encode()).hexdigest()
                meta=dict(source_id=source['source_id'],platform=source['platform'],section=title,url=url,
                          retrieved_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),snapshot_sha256=digest,
                          reason='product_not_received',product_type='physical',version=digest)
                chunks.append((cid,chunk,meta))
    version=hashlib.sha256(json.dumps(docs,sort_keys=True).encode()).hexdigest()[:16]
    name='official-'+version
    collection=chromadb.PersistentClient(path=str(ROOT/'data/chroma')).get_or_create_collection(name)
    collection.upsert(ids=[x[0] for x in chunks],documents=[x[1] for x in chunks],metadatas=[x[2] for x in chunks])
    manifest=dict(collection=name,documents=docs,chromadb_version=chromadb.__version__,embedding_model='all-MiniLM-L6-v2',limited_excerpts=excerpts)
    (target/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print('Indexed',len(chunks),'official chunks')

def fetch_sections(url):
        response=requests.get(url,timeout=30,allow_redirects=False); response.raise_for_status()
        soup=BeautifulSoup(response.text,'html.parser')
        for node in soup(['script','style','nav','footer','header']): node.decompose()
        main=soup.find('main') or soup
        sections=[]
        for heading in main.find_all(['h1','h2','h3','h4']):
            title=heading.get_text(' ',strip=True)
            if not any(term.lower() in title.lower() for term in ['product not received','best evidence','submit evidence through']): continue
            parts=[]
            for sibling in heading.next_siblings:
                if getattr(sibling,'name',None) in ['h1','h2','h3','h4']: break
                if hasattr(sibling,'get_text'): parts.append(sibling.get_text(' ',strip=True))
            text=' '.join(parts)
            if text.strip(): sections.append((title,text))
        return sections

if __name__=='__main__':
    import sys
    ingest('--excerpts' in sys.argv)


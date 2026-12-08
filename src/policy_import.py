"""Import complete official sections; manual origin stays explicitly attested."""
import datetime,hashlib,json,re
from pathlib import Path
from urllib.parse import urlparse
from .core import ROOT
URL='https://help.shopify.com/en/manual/payments/chargebacks/chargeback-process'
def import_shopify(path,url,section,retrieved_at,reviewer,attested=False,method='manual'):
 if url not in [URL,URL+'.md'] or urlparse(url).hostname!='help.shopify.com': raise ValueError('SOURCE_NOT_ALLOWLISTED')
 date=datetime.datetime.fromisoformat(retrieved_at.replace('Z','+00:00'))
 if date.tzinfo is None or date>datetime.datetime.now(datetime.timezone.utc): raise ValueError('INVALID_RETRIEVED_AT')
 if not attested or not reviewer.strip(): raise ValueError('SOURCE_ATTESTATION_REQUIRED')
 raw=Path(path).read_bytes(); text=raw.decode('utf-8-sig')
 if len(text)<200 or 'product not received' not in text.lower(): raise ValueError('INCOMPLETE_OFFICIAL_SECTION')
 from bs4 import BeautifulSoup
 if '### Product not received' in text:
  match=re.search(r'### Product not received[^\n]*\n(.*?)(?=\n### |\Z)',text,re.S)
  if not match: raise ValueError('SECTION_NOT_FOUND')
  soup=BeautifulSoup(match.group(1),'html.parser')
  row=next((r for r in soup.find_all('tr') if 'Physical products' in r.get_text()),None)
  if row is None: raise ValueError('PHYSICAL_SECTION_NOT_FOUND')
  body=row.get_text(' ',strip=True)
 else:
  body=BeautifulSoup(text,'html.parser').get_text(' ',strip=True)
  if section!='Product not received / Physical products': raise ValueError('SECTION_SCOPE_REQUIRED')
 if not all(term in body.lower() for term in ['tracking','delivery','address']): raise ValueError('INCOMPLETE_PHYSICAL_SECTION')
 digest=hashlib.sha256(raw).hexdigest(); folder=ROOT/'data/policies/imports'; folder.mkdir(parents=True,exist_ok=True)
 filename=digest+'.txt'; (folder/filename).write_bytes(raw)
 record=dict(source_id='S1',platform='shopify_payments',url=URL,original_url=url,section=section,retrieved_at=retrieved_at,
             raw_file='imports/'+filename,content_sha256=digest,body=body,body_sha256=hashlib.sha256(body.encode()).hexdigest(),
             method=method,reviewer=reviewer,attested_complete=True,authenticity='human_attested' if method=='manual' else 'official_https_fetch')
 (folder/(digest+'.json')).write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
 return record

def build_import(record):
 import chromadb
 from chromadb.utils.embedding_functions.onnx_mini_lm_l6_v2 import ONNXMiniLM_L6_V2
 ONNXMiniLM_L6_V2.DOWNLOAD_PATH=ROOT/'data/embedding'
 root=ROOT/'data/policies'; raw=(root/record['raw_file']).read_bytes()
 if hashlib.sha256(raw).hexdigest()!=record['content_sha256']: raise ValueError('SOURCE_HASH_MISMATCH')
 if hashlib.sha256(record['body'].encode()).hexdigest()!=record['body_sha256']: raise ValueError('SECTION_HASH_MISMATCH')
 name='official-import-'+record['content_sha256'][:16]
 client=chromadb.PersistentClient(path=str(ROOT/'data/chroma')); collection=client.get_or_create_collection(name)
 words=record['body'].split(); ids=[]; bodies=[]; metadata=[]
 for offset in range(0,len(words),450):
  body=' '.join(words[offset:offset+500]); cid='S1-'+hashlib.sha256(body.encode()).hexdigest()
  meta={k:record[k] for k in ['source_id','platform','url','section','retrieved_at']}
  meta.update(snapshot_sha256=record['content_sha256'],reason='product_not_received',product_type='physical',version=record['content_sha256'],original_url=record['original_url'],import_method=record['method'])
  ids.append(cid); bodies.append(body); metadata.append(meta)
 collection.upsert(ids=ids,documents=bodies,metadatas=metadata)
 manifest=dict(collection=name,documents=[{'file':record['raw_file'],'sha256':record['content_sha256']}],limited_excerpts=False,
               coverage='S1 complete physical-products subsection only; Stripe not included',embedding_model='all-MiniLM-L6-v2',chromadb_version=chromadb.__version__)
 temporary=root/'manifest.next.json'; temporary.write_text(json.dumps(manifest,indent=2),encoding='utf-8'); temporary.replace(root/'manifest.json')
 return manifest

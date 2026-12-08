import argparse,json
from src.policy_import import import_shopify,build_import
p=argparse.ArgumentParser(); p.add_argument('--file',required=True); p.add_argument('--url',required=True); p.add_argument('--section',default='Product not received / Physical products'); p.add_argument('--retrieved-at',required=True); p.add_argument('--reviewer',required=True); p.add_argument('--attest-complete',action='store_true'); p.add_argument('--method',choices=['manual','official_https_fetch'],default='manual'); p.add_argument('--build',action='store_true'); a=p.parse_args()
r=import_shopify(a.file,a.url,a.section,a.retrieved_at,a.reviewer,a.attest_complete,a.method)
if a.build: build_import(r)
print(json.dumps({'source_id':r['source_id'],'sha256':r['content_sha256'],'method':r['method'],'built':a.build}))

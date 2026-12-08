"""Persist review fingerprints and export diagnostics without appeal text."""
import datetime,hashlib,io,json,zipfile
from .core import db
from .evidence import verified_files
from .analysis import validate_analysis
from .rules import appeal_gate

def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode()).hexdigest()

def fingerprint(item,analysis,draft,rules):
    files=verified_files(item)
    return dict(case_id=item['case']['case_id'],run_id=analysis['run_id'],
                draft_hash=digest(draft),analysis_hash=digest(analysis),
                evidence_hash=digest([(e['evidence_id'],hashlib.sha256(b).hexdigest()) for e,b in files]),
                source_hash=digest(item),policy_snapshot_hash=digest(rules))

def save_review(item,analysis,draft,rules,reviewer,acknowledged):
    if not reviewer.strip(): raise ValueError('REVIEWER_REQUIRED')
    errors=appeal_gate(item,analysis,rules)
    if errors: raise ValueError(','.join(errors))
    validate_analysis(analysis,item,analysis['run_id'],rules)
    if draft!='\n\n'.join(b['text_en'] for b in analysis['response_blocks']):
        raise ValueError('EDITED_DRAFT_REQUIRES_REVALIDATION')
    if analysis['disposition']!='eligible_for_draft' or any(i['severity']=='critical' for i in analysis['issues']):
        raise ValueError('NOT_READY_FOR_REVIEW')
    required={i['issue_id'] for i in analysis['issues'] if i['severity']=='major'}
    if not required<=set(acknowledged): raise ValueError('MAJOR_ACK_REQUIRED')
    record=fingerprint(item,analysis,draft,rules)
    record.update(reviewer_label=reviewer,reviewed_at=__import__('src.clock',fromlist=['now']).now().isoformat(),acknowledged=sorted(acknowledged))
    with db() as conn:
        conn.execute('CREATE TABLE IF NOT EXISTS reviews (run_id TEXT PRIMARY KEY, record TEXT)')
        conn.execute('INSERT OR REPLACE INTO reviews VALUES (?,?)',(analysis['run_id'],json.dumps(record)))
    from .tasks import save
    save(analysis['run_id'],analysis['case_id'],'reviewed')
    return record

def require_current_review(item,analysis,draft,rules):
    deadline=item['case'].get('deadline_at')
    if not deadline or datetime.datetime.fromisoformat(deadline.replace('Z','+00:00'))<=__import__('src.clock',fromlist=['now']).now():
        raise ValueError('DEADLINE_EXPIRED_OR_UNKNOWN')
    current=fingerprint(item,analysis,draft,rules)
    with db() as conn:
        conn.execute('CREATE TABLE IF NOT EXISTS reviews (run_id TEXT PRIMARY KEY, record TEXT)')
        row=conn.execute('SELECT record FROM reviews WHERE run_id=?',(analysis['run_id'],)).fetchone()
    if not row: raise ValueError('REVIEW_REQUIRED')
    review=json.loads(row[0])
    if any(review.get(k)!=v for k,v in current.items()): raise ValueError('REVIEW_INVALIDATED')
    return review

def diagnostic_package(item,analysis,trace=None):
    safe=dict(analysis,response_blocks=[])
    if safe['disposition']=='eligible_for_draft': safe['disposition']='needs_evidence'
    entries={'NOTICE.txt':'SIMULATED — 不可作为就绪申诉包。',
             'case_analysis.json':json.dumps(safe,ensure_ascii=False,indent=2),
             'tool_trace.json':json.dumps(trace or [],ensure_ascii=False,indent=2)}
    entries={k:v.encode('utf-8') for k,v in entries.items()}
    try:
        for entry,data in verified_files(item): entries[entry['relative_path']]=data
    except ValueError as exc: entries['attachment_error.txt']=str(exc).encode()
    manifest=[dict(path=k,sha256=hashlib.sha256(v).hexdigest(),size_bytes=len(v),
                   mime_type='application/json' if k.endswith('.json') else 'text/plain',simulated=True) for k,v in entries.items()]
    entries['evidence_manifest.json']=json.dumps(manifest,indent=2).encode()
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w',zipfile.ZIP_DEFLATED) as z:
        for name,content in entries.items(): z.writestr(name,content)
    return data.getvalue()

def verified_policy_rules(item):
    from .core import ROOT
    try:
        policy_manifest=json.loads((ROOT/'data/policies/manifest.json').read_text(encoding='utf-8'))
    except (OSError,ValueError):
        raise ValueError('INDEX_UNAVAILABLE') from None
    if policy_manifest.get('limited_excerpts'):
        raise ValueError('LIMITED_RULE_CORPUS_REQUIRES_COMPLETION')
    from .rag import search
    return search('physical product not received delivery evidence',item['case']['payment_platform'])

def appeal_package(item,analysis,draft,rules):
    """Export only validated, reviewed content with a current official snapshot."""
    errors=appeal_gate(item,analysis,rules)
    if errors:
        from .tasks import save
        save(analysis['run_id'],analysis['case_id'],'manual_review')
        raise ValueError(','.join(errors))
    validate_analysis(analysis,item,analysis['run_id'],rules)
    canonical='\n\n'.join(b['text_en'] for b in analysis['response_blocks'])
    if draft!=canonical: raise ValueError('EDITED_DRAFT_REQUIRES_REVALIDATION')
    trusted=verified_policy_rules(item)
    validate_analysis(analysis,item,analysis['run_id'],trusted)
    review=require_current_review(item,analysis,draft,rules)
    entries={'response.md':('SIMULATED — Working materials; not submitted.\n\n'+draft).encode(),
             'case_analysis.json':json.dumps(analysis,ensure_ascii=False,indent=2).encode(),
             'policy_references.json':json.dumps(rules,ensure_ascii=False,indent=2).encode(),
             'review_record.json':json.dumps(review,indent=2).encode()}
    from .tasks import get
    task=get(analysis['run_id'])
    if task and task['mode']=='single_agent':
        entries['agent_report.json']=json.dumps(task['payload'].get('report'),ensure_ascii=False,indent=2).encode()
        entries['execution_metrics.json']=json.dumps(task['payload'].get('telemetry'),ensure_ascii=False,indent=2).encode()
    for entry,content in verified_files(item): entries[entry['relative_path']]=content
    from .core import ROOT
    policy_root=(ROOT/'data/policies').resolve()
    policy_manifest=json.loads((policy_root/'manifest.json').read_text(encoding='utf-8'))
    entries['policy_snapshot_manifest.json']=json.dumps(policy_manifest,indent=2).encode()
    for record in policy_manifest['documents']:
        path=(policy_root/record['file']).resolve()
        if policy_root not in path.parents: raise ValueError('POLICY_PATH_FORBIDDEN')
        content=path.read_bytes()
        if hashlib.sha256(content).hexdigest()!=record['sha256']: raise ValueError('POLICY_HASH_MISMATCH')
        entries['policy_snapshots/'+path.name]=content
    manifest=[dict(path=k,sha256=hashlib.sha256(v).hexdigest(),size_bytes=len(v),
                   mime_type='application/json' if k.endswith('.json') else 'text/plain',simulated=True) for k,v in entries.items()]
    entries['evidence_manifest.json']=json.dumps(manifest,indent=2).encode()
    with db() as conn:
        conn.execute('CREATE TABLE IF NOT EXISTS exports (run_id TEXT, version INTEGER, sha256 TEXT, PRIMARY KEY(run_id,version))')
        conn.execute('BEGIN IMMEDIATE')
        version=conn.execute('SELECT COALESCE(MAX(version),0)+1 FROM exports WHERE run_id=?',(analysis['run_id'],)).fetchone()[0]
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,'w',zipfile.ZIP_DEFLATED) as z:
            for name,content in entries.items(): z.writestr(name,content)
        data=buffer.getvalue()
        conn.execute('INSERT INTO exports VALUES (?,?,?)',(analysis['run_id'],version,hashlib.sha256(data).hexdigest()))
    from .tasks import save
    save(analysis['run_id'],analysis['case_id'],'exported')
    return f"{analysis['case_id']}_{analysis['run_id']}_v{version}.zip",data

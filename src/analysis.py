"""Conservative fact support: only exact, located source statements pass.

Free-form semantic paraphrases require a future reviewed semantic validator;
they cannot pass merely by presenting an existing evidence ID.
"""
import json
from jsonschema import validate
from .core import ROOT

def pointer(document, locator):
    if not locator.startswith('/'):
        raise ValueError('INVALID_LOCATOR')
    for part in locator[1:].split('/'):
        part=part.replace('~1','/').replace('~0','~')
        document=document[int(part)] if isinstance(document,list) else document[part]
    return document

def render_fact(fact):
    support=fact['supports'][0]
    reference=' ['+support['evidence_id']+' '+support['locator']+']'
    if fact['kind']=='semantic_claim':
        return 'The customer message states: '+json.dumps(fact['claim'],ensure_ascii=False)+'.'+reference
    field,value=fact['claim'].split(' = ',1)
    labels={'/order_id':'Order identifier','/amount_minor':'Recorded order amount in minor currency units',
            '/currency':'Order currency','/refund_amount_minor':'Recorded refunded amount in minor currency units (None means unknown)','/status':'Carrier-reported delivery status','/tracking_number':'Tracking number'}
    if field.startswith('/events/'):
        label='Tracking event '+str(int(field.split('/')[2])+1)+' '+('timestamp (UTC)' if field.endswith('/at') else 'status')
    else: label=labels.get(field,'Recorded field '+field)
    return label+': '+str(json.loads(value))+'.'+reference

def validate_analysis(analysis, item, run_id, rules):
    validate(analysis,json.loads((ROOT/'contracts/analysis.schema.json').read_text()))
    if analysis['case_id']!=item['case']['case_id'] or analysis['run_id']!=run_id:
        raise ValueError('ANALYSIS_SCOPE_MISMATCH')
    records={f"E-{analysis['case_id']}-{key.upper()}":item[key]
             for key in ['order','tracking','messages','store_policy']}
    facts={}; rendered={}
    for fact in analysis['facts']:
        if fact['fact_id'] in facts: raise ValueError('DUPLICATE_FACT')
        for support in fact['supports']:
            try: value=pointer(records[support['evidence_id']],support['locator'])
            except (KeyError,IndexError,TypeError,ValueError): raise ValueError('INVALID_SUPPORT') from None
            if fact['kind']=='semantic_claim':
                start,end=support['quote_start'],support['quote_end']
                if not isinstance(value,str) or start is None or end is None or not 0<=start<end<=len(value):
                    raise ValueError('INVALID_QUOTE_RANGE')
                if value[start:end]!=support['quote'] or fact['claim']!=support['quote']:
                    raise ValueError('UNSUPPORTED_SEMANTIC_CLAIM')
            else:
                expected=support['locator']+' = '+json.dumps(value,ensure_ascii=False,sort_keys=True)
                if fact['claim']!=expected: raise ValueError('UNSUPPORTED_FACT')
        facts[fact['fact_id']]=fact['claim']
        rendered[fact['fact_id']]=render_fact(fact)
    for ref in analysis['rule_references']:
        if ref['platform']!=item['case']['payment_platform'] or not any(all(r.get(k)==v for k,v in ref.items()) for r in rules):
            raise ValueError('UNSUPPORTED_RULE')
    for block in analysis['response_blocks']:
        if not block['fact_ids'] or any(fid not in facts for fid in block['fact_ids']):
            raise ValueError('INVALID_BODY_REFERENCE')
        if block['text_en'] not in ['\n'.join(facts[fid] for fid in block['fact_ids']),'\n'.join(rendered[fid] for fid in block['fact_ids'])]:
            raise ValueError('UNSUPPORTED_BODY')
    return True

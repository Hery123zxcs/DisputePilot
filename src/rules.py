"""Final deterministic appeal gate. Fail closed on unknown evidence."""
import datetime
from .evidence import verified_files

def appeal_gate(item,analysis,rules,now=None):
    from .clock import now as current_time
    now=now or current_time()
    c,o,t=item['case'],item['order'],item['tracking']
    errors=[]
    if c['reason']!='product_not_received' or c['product_type']!='physical': errors.append('OUT_OF_SCOPE')
    if c['order_id']!=o['order_id'] or c['merchant_id']!=o['merchant_id']: errors.append('FORBIDDEN')
    try:
        if datetime.datetime.fromisoformat(c['deadline_at'].replace('Z','+00:00'))<=now: errors.append('EXPIRED')
    except (ValueError,TypeError,AttributeError): errors.append('DEADLINE_UNKNOWN')
    if o.get('refund_amount_minor')!=0: errors.append('REFUND_REQUIRES_REVIEW')
    if not t or t.get('status')!='delivered': errors.append('NOT_DELIVERED')
    else:
        if t.get('tracking_number')!=o.get('tracking_number'): errors.append('TRACKING_MISMATCH')
        delivery=[e for e in t.get('events',[]) if e.get('status')=='delivered']
        if not delivery or not all(e.get('at') for e in delivery): errors.append('DELIVERY_TIME_MISSING')
        for key in ['country','postal_code','street','unit']:
            a=o.get('shipping_address',{}); b=t.get('delivery_address') or {}
            if key not in a or key not in b: errors.append('ADDRESS_UNKNOWN'); break
            if str(a[key]).strip().casefold()!=str(b[key]).strip().casefold(): errors.append('ADDRESS_MISMATCH'); break
    texts=[m['body'].lower() for m in item.get('messages') or []]
    if any('i received' in s for s in texts) and any('not received' in s for s in texts): errors.append('MESSAGE_CONFLICT')
    if item.get('faults'): errors.append('UNRESOLVED_TOOL_FAILURE')
    try:
        files=verified_files(item)
        if not any(e['evidence_id'].endswith('-TRACKING') for e,_ in files): errors.append('TRACKING_ATTACHMENT_MISSING')
    except ValueError as exc: errors.append(str(exc))
    if not rules or not analysis['rule_references']: errors.append('RULES_MISSING')
    if any(i['severity']=='critical' for i in analysis['issues']): errors.append('CRITICAL_ISSUES')
    if analysis['disposition']!='eligible_for_draft': errors.append('NOT_READY')
    return sorted(set(errors))

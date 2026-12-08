"""Optional administrator-verified price snapshot; never infer missing usage."""
import json,os
from decimal import Decimal
from pathlib import Path

def price_events(events):
    path=os.environ.get('DISPUTEPILOT_VERIFIED_PRICES')
    if not path: return None
    try:
        config=json.loads(Path(path).read_text(encoding='utf-8'))
        if config.get('verified') is not True or not config.get('source_url') or not config.get('verified_at'): return None
        amounts=[]
        for event in events:
            rates=config['models'][event['model']]; usage=event.get('usage') or {}
            parts=[('prompt_cache_hit_tokens','cached_input_per_million'),('prompt_cache_miss_tokens','input_per_million'),('completion_tokens','output_per_million')]
            if any(not isinstance(usage.get(key),int) or rates.get(rate) is None for key,rate in parts): return None
            if any(Decimal(str(rates[rate]))<0 for _,rate in parts): return None
            amount=sum(Decimal(usage[key])*Decimal(str(rates[rate]))/Decimal(1000000) for key,rate in parts)
            amounts.append(amount)
        for event,amount in zip(events,amounts): event['cost']=float(amount)
        return dict(amount=float(sum(amounts)),currency=config['currency'],source_url=config['source_url'],verified_at=config['verified_at'])
    except (OSError,ValueError,KeyError,TypeError,ArithmeticError): return None

import copy,datetime,unittest
from src.core import load,analyze
from src.rules import appeal_gate
from src.exporter import appeal_package

class GateTests(unittest.TestCase):
    def setUp(self):
        self.item=load()[0]
        _,self.analysis=analyze(self.item)
        self.now=datetime.datetime(2026,12,1,8,tzinfo=datetime.timezone.utc)
    def gate(self): return appeal_gate(self.item,self.analysis,[],self.now)
    def test_no_rules(self): self.assertIn('RULES_MISSING',self.gate())
    def test_expired(self):
        self.item['case']['deadline_at']='2026-11-01T00:00:00Z'
        self.assertIn('EXPIRED',self.gate())
    def test_refund_unknown(self):
        self.item['order']['refund_amount_minor']=None
        self.assertIn('REFUND_REQUIRES_REVIEW',self.gate())
    def test_address_unknown(self):
        self.item['tracking']['delivery_address']={'city':'Demo City'}
        self.assertIn('ADDRESS_UNKNOWN',self.gate())
    def test_address_mismatch(self):
        self.item['tracking']['delivery_address']['street']='Other'
        self.assertIn('ADDRESS_MISMATCH',self.gate())
    def test_missing_delivery_time(self):
        self.item['tracking']['events']=[]
        self.assertIn('DELIVERY_TIME_MISSING',self.gate())
    def test_export_cannot_bypass_gate(self):
        with self.assertRaises(ValueError): appeal_package(self.item,self.analysis,'invented',[])

if __name__=='__main__': unittest.main()

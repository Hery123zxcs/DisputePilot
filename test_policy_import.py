import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from src.policy_import import import_shopify,URL
class ImportTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory(); self.root=Path(self.temp.name); self.file=self.root/'section.txt'
  self.file.write_text('Product not received / Physical products. Tracking information includes carrier name and tracking number. Delivery confirmation includes carrier proof. Shipping address verification must compare the checkout address. Carrier communications include delivery notifications.',encoding='utf-8')
 def tearDown(self): self.temp.cleanup()
 def call(self,**overrides):
  args=dict(path=self.file,url=URL,section='Product not received / Physical products',retrieved_at='2026-12-01T08:00:00Z',reviewer='TEST',attested=True)
  args.update(overrides)
  with patch('src.policy_import.ROOT',self.root): return import_shopify(**args)
 def test_external_domain_rejected(self):
  with self.assertRaisesRegex(ValueError,'SOURCE_NOT_ALLOWLISTED'): self.call(url='https://example.com')
 def test_attestation_required(self):
  with self.assertRaisesRegex(ValueError,'SOURCE_ATTESTATION_REQUIRED'): self.call(attested=False)
 def test_metadata_and_raw_hash(self):
  import hashlib
  r=self.call(); self.assertEqual(r['content_sha256'],hashlib.sha256(self.file.read_bytes()).hexdigest()); self.assertEqual(r['authenticity'],'human_attested'); self.assertEqual(r['original_url'],URL)
 def test_missing_date_timezone(self):
  with self.assertRaisesRegex(ValueError,'INVALID_RETRIEVED_AT'): self.call(retrieved_at='2026-12-01')
if __name__=='__main__': unittest.main()


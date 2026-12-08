"""Local integration only: policy backend is a named test double."""
import io,json,hashlib,unittest
from unittest.mock import patch
from src.core import load
from src.workflow import preview
from src.exporter import save_review,appeal_package
from test_workflow import RULE
class ExportIntegrationTests(unittest.TestCase):
 def setUp(self):
  self.item=load()[0]
  _,self.a,self.hits=preview(self.item,lambda *args:[RULE])
  self.body='\n\n'.join(b['text_en'] for b in self.a['response_blocks'])
  self.acks=[i['issue_id'] for i in self.a['issues'] if i['severity']=='major']
 def approve(self): save_review(self.item,self.a,self.body,self.hits,'TEST REVIEWER',self.acks)
 def test_zip_and_versions(self):
  import zipfile
  self.approve()
  with patch('src.exporter.verified_policy_rules',return_value=self.hits):
   name,data=appeal_package(self.item,self.a,self.body,self.hits)
   name2,data2=appeal_package(self.item,self.a,self.body,self.hits)
  self.assertTrue(name.endswith('_v1.zip')); self.assertTrue(name2.endswith('_v2.zip'))
  with zipfile.ZipFile(io.BytesIO(data)) as z:
   for name in ['response.md','case_analysis.json','evidence_manifest.json','policy_references.json','review_record.json']: self.assertIn(name,z.namelist())
   for entry in json.loads(z.read('evidence_manifest.json')):
    content=z.read(entry['path'])
    self.assertEqual(hashlib.sha256(content).hexdigest(),entry['sha256'])
    self.assertEqual(len(content),entry['size_bytes'])
 def test_no_review_direct_export(self):
  with patch('src.exporter.verified_policy_rules',return_value=self.hits):
   with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'): appeal_package(self.item,self.a,self.body,self.hits)
 def test_major_not_acknowledged(self):
  with self.assertRaisesRegex(ValueError,'MAJOR_ACK_REQUIRED'): save_review(self.item,self.a,self.body,self.hits,'test',[])
 def test_edited_body_cannot_export(self):
  self.approve()
  with self.assertRaisesRegex(ValueError,'EDITED_DRAFT_REQUIRES_REVALIDATION'): appeal_package(self.item,self.a,self.body+' invented',self.hits)
if __name__=='__main__': unittest.main()

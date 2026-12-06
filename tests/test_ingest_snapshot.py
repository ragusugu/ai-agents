"""Host ingest updates one bound manifest; unrelated source pins stay immutable."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from agent_loop.tools import AgentBackends
from tool_calling.backends import ToolError


class IngestSnapshot(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory();self.addCleanup(folder.cleanup)
        self.base=Path(folder.name);self.data=self.base/'data';self.data.mkdir()
        (self.data/'orders.db').write_bytes(b'synthetic bytes for hashing only; no database query')
        (self.data/'catalog.csv').write_text('sku,unit_price\nSYNTHETIC,1.20\n')
        (self.data/'policies').mkdir();(self.data/'policies/a.md').write_text('Synthetic unchanged source')
        self.db=self.base/'index';self.db.mkdir()
        self.backend=AgentBackends(data_dir=self.data,db_dir=self.db)
        self.before=dict(self.backend._pinned)

    def publish(self):
        (self.db/'desk-policies.json').write_text(json.dumps({'fingerprint':'synthetic-configuration'}))
        return {'db_dir':str(self.db),'fingerprint':'synthetic-configuration','local_only':True}

    def test_verified_bound_manifest_updates_without_repinning_other_sources(self):
        receipt=self.publish();self.backend.accept_ingest_snapshot(receipt);self.backend.assert_snapshot()
        self.assertEqual({k:v for k,v in self.backend._pinned.items() if k in self.before},self.before)
        (self.data/'orders.db').write_bytes(b'Unexpected concurrent modification')
        with self.assertRaises(ToolError):self.backend.assert_snapshot()

    def test_unrelated_change_cannot_be_blessed_by_an_ingest_completion(self):
        receipt=self.publish();(self.data/'catalog.csv').write_text('unexpected source replacement')
        with self.assertRaises(ToolError):self.backend.accept_ingest_snapshot(receipt)
        self.assertEqual(self.backend._pinned,self.before)

    def test_other_index_wrong_fingerprint_or_untrusted_receipt_is_rejected(self):
        receipt=self.publish()
        for altered in ({**receipt,'db_dir':str(self.base/'other')}, {**receipt,'fingerprint':'wrong'}, {**receipt,'local_only':False}):
            with self.subTest(receipt=altered):
                with self.assertRaises(ToolError):self.backend.accept_ingest_snapshot(altered)
                self.assertEqual(self.backend._pinned,self.before)

    def test_missing_or_malformed_completion_manifest_is_rejected(self):
        receipt=self.publish()
        for raw in ('[]','{"fingerprint":"wrong"}','not-json'):
            with self.subTest(raw=raw):
                (self.db/'desk-policies.json').write_text(raw)
                with self.assertRaises(ToolError):self.backend.accept_ingest_snapshot(receipt)
                self.assertEqual(self.backend._pinned,self.before)
        (self.db/'desk-policies.json').unlink()
        with self.assertRaises(ToolError):self.backend.accept_ingest_snapshot(receipt)

    def test_valid_other_index_does_not_repin_the_current_run(self):
        other=self.base/'other';other.mkdir();(other/'desk-policies.json').write_text('{"fingerprint":"other"}')
        self.backend.accept_ingest_snapshot({'db_dir':str(other),'fingerprint':'other','local_only':True})
        self.assertEqual(self.backend._pinned,self.before);self.backend.assert_snapshot()

if __name__=='__main__':unittest.main()

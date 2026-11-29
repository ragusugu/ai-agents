"""Offline proof that restart, retries and demos cannot reset the shared cap."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
from validation_budget import PersistedBudgetClient, ENDPOINT, validate_ledger_reference
from model import DeskError


class SharedBudgetTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[2]/".desk")
        self.addCleanup(self.folder.cleanup)
        self.path=Path(self.folder.name)/"ledger.json"
        self.binding=dict(cap=2,endpoint=ENDPOINT,model="fixture",max_output_tokens=1024,reasoning_effort="none")
        self.sdk=Mock()
        self.sdk.meta.endpoint_url=ENDPOINT
        self.sdk.meta.config.retries={"total_max_attempts":1}
        self.sdk.converse.return_value={"usage":{"inputTokens":2,"outputTokens":1}}
        factory=patch("evaluate.make_client",return_value=self.sdk)
        factory.start();self.addCleanup(factory.stop)

    def call(self,client):
        return client.converse(modelId="fixture",inferenceConfig={"maxTokens":1024},messages=[])

    def test_restart_and_demo_share_cap_and_reserve_before_network(self):
        evaluation=PersistedBudgetClient(self.path,self.binding,phase="evaluation")
        def accepted(**kwargs):
            self.assertEqual(len(json.loads(self.path.read_text())["requests"]),1)
            self.assertEqual(kwargs["additionalModelRequestFields"],{"reasoning_effort":"none"})
            return {}
        self.sdk.converse.side_effect=accepted
        self.call(evaluation)
        self.sdk.converse.side_effect=None
        demos=PersistedBudgetClient(self.path,self.binding,phase="demos")
        self.call(demos)
        restarted=PersistedBudgetClient(self.path,self.binding,phase="evaluation")
        with self.assertRaisesRegex(DeskError,"budget"):
            self.call(restarted)
        self.assertEqual(self.sdk.converse.call_count,2)
        self.assertEqual([r["phase"] for r in json.loads(self.path.read_text())["requests"]],["evaluation","demos"])

    def test_failure_is_charged_and_stream_usage_is_persisted(self):
        client=PersistedBudgetClient(self.path,self.binding,phase="evaluation")
        self.sdk.converse.side_effect=RuntimeError("offline timeout")
        with self.assertRaises(RuntimeError):self.call(client)
        self.sdk.converse_stream.return_value={"stream":iter([{"metadata":{"usage":{"inputTokens":5,"outputTokens":3}}}])}
        list(client.converse_stream(modelId="fixture",inferenceConfig={"maxTokens":10})["stream"])
        ledger=json.loads(self.path.read_text())
        self.assertFalse(ledger["requests"][0]["accepted"])
        self.assertEqual(ledger["requests"][1]["usage"]["outputTokens"],3)

    def test_model_cap_endpoint_retry_and_binding_are_fail_closed(self):
        client=PersistedBudgetClient(self.path,self.binding,phase="evaluation")
        for model,limit in (("wrong",1),("fixture",1025)):
            with self.assertRaises(DeskError):client.converse(modelId=model,inferenceConfig={"maxTokens":limit})
        with self.assertRaisesRegex(DeskError,"binding"):
            PersistedBudgetClient(self.path,{**self.binding,"cap":3},phase="demos")
        self.sdk.meta.config.retries={"total_max_attempts":2}
        with self.assertRaisesRegex(DeskError,"retry"):
            PersistedBudgetClient(self.path,self.binding,phase="demos")
        self.sdk.converse.assert_not_called()

    def test_failed_reservation_write_never_sends_request(self):
        client=PersistedBudgetClient(self.path,self.binding,phase="evaluation")
        with patch("validation_budget.strict_save",side_effect=OSError("disk full")),self.assertRaises(OSError):
            self.call(client)
        self.sdk.converse.assert_not_called()
        self.assertEqual(json.loads(self.path.read_text())["requests"],[])

    def test_resume_and_demo_cannot_replace_bound_ledger(self):
        PersistedBudgetClient(self.path,self.binding,phase="evaluation")
        report={"shared_ledger":str(self.path),"provider_runs":[{"requests":[{}]}]}
        self.assertEqual(validate_ledger_reference(report,self.path,require_existing=True),self.path.resolve())
        with self.assertRaisesRegex(DeskError,"existing shared ledger"):
            validate_ledger_reference(report,self.path.with_name("fresh.json"))
        self.assertFalse(self.path.with_name("fresh.json").exists())
        with self.assertRaisesRegex(DeskError,"no shared ledger"):
            validate_ledger_reference({},self.path,require_existing=True)
        self.path.unlink()
        with self.assertRaisesRegex(DeskError,"existing shared ledger"):
            validate_ledger_reference(report,self.path)
        self.sdk.converse.assert_not_called()


if __name__=="__main__":unittest.main()

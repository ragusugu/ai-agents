"""Current Desk contract checks, independent of historical branch layouts."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import boto3
import desk,model,session

class SessionIntegrity(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.folder=Path(self.tmp.name)
        self.stack=contextlib.ExitStack();self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(session,"SAVE_DIR",str(self.folder)))
        self.stack.enter_context(patch.dict(os.environ,{"AWS_EC2_METADATA_DISABLED":"true","DESK_REQUIRE_GATEWAY":"0"}))
        self.stack.enter_context(patch("botocore.endpoint.Endpoint._send",side_effect=AssertionError("NO TRANSPORT")))

    def state(self):
        return {"model":"synthetic","messages":[{"role":"user","content":[{"text":"தமிழ் MS-10422"}]},{"role":"assistant","content":[{"text":"Exact 18.50 per EA"}]}],"total_in":12,"total_out":3}

    def test_real_sdk_has_one_transport_attempt_in_every_factory_mode(self):
        import provider_context
        native=boto3.session.Session(aws_access_key_id="synthetic",aws_secret_access_key="synthetic",region_name="us-east-1")
        token=provider_context.factory.set(None)
        try:
            with patch.object(model,"selected_account",return_value=SimpleNamespace(region="us-east-1")),patch.object(model,"make_aws_session",return_value=native),patch("observability.instrument_client",side_effect=lambda c:c):
                for single in [False,True]:
                    with self.subTest(single_attempt=single):
                        client=model.make_client(single_attempt=single)
                        try:self.assertEqual(client.meta.config.retries["total_max_attempts"],1)
                        finally:client.close()
        finally:provider_context.factory.reset(token)

    def test_interrupted_json_write_preserves_previously_saved_session(self):
        session.save_session("safe",self.state());path=self.folder/"safe.json";before=path.read_bytes()
        def broken(data,stream,**kwargs):
            stream.write('{"messages":')
            raise OSError("synthetic disk full")
        with patch.object(session.json,"dump",side_effect=broken),self.assertRaises(model.DeskError):session.save_session("safe",self.state())
        self.assertEqual(path.read_bytes(),before)
        self.assertEqual(json.loads(path.read_text(encoding='utf-8'))["total_in"],12)

    def test_invalid_saved_state_cannot_escape_as_raw_error(self):
        invalid=[[],{"messages":[{}]},{"messages":[],"total_in":-1},{"messages":[],"total_out":True},{"messages":[{"role":"assistant","content":[{"text":"unpaired"}]}]}]
        for value in invalid:
            with self.subTest(value=value):
                (self.folder/"invalid.json").write_text(json.dumps(value))
                with self.assertRaises(model.DeskError):session.load_session("invalid")

    def test_valid_unicode_state_roundtrips_without_changing_model_or_values(self):
        data=self.state();session.save_session("valid",data);loaded=session.load_session("valid")
        for key,value in data.items():self.assertEqual(loaded[key],value)

    def test_bad_load_does_not_replace_current_successful_history(self):
        state=self.state();before=json.loads(json.dumps(state));(self.folder/"bad.json").write_text('{"messages":[{}]}')
        with patch.object(desk.ui,"enabled",return_value=False),contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            self.assertTrue(desk.handle_command("/load bad",state))
        self.assertEqual(state,before)

    def test_invalid_rates_fail_as_configuration_error(self):
        for rate in ["not-a-rate","NaN","Infinity","-1"]:
            with self.subTest(rate=rate),patch.dict(os.environ,{"DESK_PRICE_IN":rate,"DESK_PRICE_OUT":"22"}):
                with self.assertRaises(model.DeskError):model.estimate_cost({"inputTokens":12,"outputTokens":3})

    def test_invalid_cli_token_limit_is_clean_before_provider_creation(self):
        with patch.dict(os.environ,{"DESK_MAX_TOKENS":"not-integer"}),patch.object(desk,"get_model",return_value="synthetic"),patch.object(desk,"make_client",side_effect=AssertionError("CLIENT CREATED")),patch.object(desk.ui,"enabled",return_value=False),contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(desk._dispatch_cli(["ask","synthetic question","--direct","--no-rag"])[0],1)

if __name__=="__main__":unittest.main()

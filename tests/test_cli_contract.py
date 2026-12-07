"""Offline C1 acceptance: real SDK settings, bounded retries and CLI failures."""
import contextlib
import io
import os
import unittest
from unittest.mock import Mock, patch
import boto3
from botocore.exceptions import ClientError, NoCredentialsError
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import desk
import model as provider


def reply(text="Synthetic answer.", stop="end_turn"):
    events=[{"contentBlockDelta":{"contentBlockIndex":0,"delta":{"text":text}}},
            {"contentBlockStop":{"contentBlockIndex":0}},
            {"messageStop":{"stopReason":stop}},
            {"metadata":{"usage":{"inputTokens":12,"outputTokens":3}}}]
    return {"stream":iter(events)}


class CliContract(unittest.TestCase):
    def setUp(self):
        self.env=patch.dict(os.environ,{**{k:os.environ[k] for k in ("SYSTEMROOT","WINDIR","TEMP","TMP") if k in os.environ},"DESK_AWS_ACCOUNT":"original","DESK_MODEL":"synthetic-model","DESK_MAX_TOKENS":"4000",
            "DESK_PRICE_IN":"4.4","DESK_PRICE_OUT":"22","DESK_SIMULATE":"",
            "AWS_ACCESS_KEY_ID":"synthetic-key","AWS_SECRET_ACCESS_KEY":"synthetic-secret",
            "AWS_SESSION_TOKEN":"synthetic-token","AWS_EC2_METADATA_DISABLED":"true",
            "AWS_CONFIG_FILE":os.devnull,"AWS_SHARED_CREDENTIALS_FILE":os.devnull},clear=True)
        self.env.start();self.addCleanup(self.env.stop)
        guard=patch("botocore.endpoint.Endpoint._send",side_effect=AssertionError("NO NETWORK"));guard.start();self.addCleanup(guard.stop)
        session=patch.object(boto3,"DEFAULT_SESSION",None);session.start();self.addCleanup(session.stop)

    def cli(self,client,*extra,question="Synthetic question"):
        out,err=io.StringIO(),io.StringIO()
        with patch.object(desk,"make_client",return_value=client) as factory, contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
            result=desk.main(["ask",question,"--direct","--no-rag",*extra])
        return result,out.getvalue(),err.getvalue(),factory

    def test_actual_sdk_configuration_has_one_total_attempt(self):
        client=desk.make_client()
        try:self.assertEqual(client.meta.config.retries["total_max_attempts"],1)
        finally:client.close()

    def test_retryable_failure_has_exactly_three_calls_and_two_backoffs(self):
        client=Mock();client.converse_stream.side_effect=ClientError({"Error":{"Code":"ThrottlingException","Message":"synthetic"}},"Converse")
        with patch.object(provider.time,"sleep") as sleep,patch.object(provider.random,"uniform",return_value=0):
            code,out,err,_=self.cli(client)
        self.assertEqual(code,1);self.assertEqual(client.converse_stream.call_count,3)
        self.assertEqual([c.args[0] for c in sleep.call_args_list],[1,2])
        self.assertIn("Giving up after 3 attempts",err);self.assertNotIn("Traceback",err)

    def test_retry_then_success_keeps_original_question_and_footer(self):
        client=Mock();client.converse_stream.side_effect=[ClientError({"Error":{"Code":"ThrottlingException","Message":"synthetic"}},"Converse"),reply()]
        with patch.object(provider.time,"sleep"):
            code,out,err,_=self.cli(client)
        self.assertEqual(code,0);self.assertIn("Synthetic answer.",out);self.assertRegex(out,r"attempts:? 2")
        self.assertIn("failed-request usage unavailable",out)
        self.assertNotIn("estimated cost",out)
        for c in client.converse_stream.call_args_list:self.assertEqual(c.kwargs["messages"][0]["content"],[{"text":"Synthetic question"}])

    def test_success_without_failed_usage_has_priced_footer(self):
        client=Mock();client.converse_stream.return_value=reply()
        code,out,err,_=self.cli(client)
        self.assertEqual(code,0);self.assertIn("$0.000119",out)
        self.assertNotIn("failed-request usage unavailable",out)

    def test_nonretryable_failure_is_not_repeated(self):
        client=Mock();client.converse_stream.side_effect=ClientError({"Error":{"Code":"AccessDeniedException","Message":"synthetic"}},"Converse")
        code,_,err,_=self.cli(client)
        self.assertEqual(code,1);self.assertEqual(client.converse_stream.call_count,1);self.assertIn("not retryable",err)

    def test_invalid_local_configuration_cannot_create_client(self):
        for key,values in [("DESK_MAX_TOKENS",["invalid","0","-1"]),("DESK_PRICE_IN",["invalid","NaN","Infinity","-1"])]:
            for value in values:
                with self.subTest(key=key,value=value),patch.dict(os.environ,{key:value}):
                    code,_,err,factory=self.cli(Mock())
                    self.assertEqual(code,1);factory.assert_not_called();self.assertNotIn("Traceback",err)
        for value in ["nan","inf","-0.1","1.1"]:
            with self.subTest(temperature=value):
                code,_,_,factory=self.cli(Mock(),"--temperature",value)
                self.assertEqual(code,1);factory.assert_not_called()
        code,_,_,factory=self.cli(Mock(),question=" ")
        self.assertEqual(code,1);factory.assert_not_called()

    def test_missing_credentials_reports_one_clear_cli_error(self):
        client=Mock();client.converse_stream.side_effect=NoCredentialsError()
        code,_,err,_=self.cli(client)
        self.assertEqual(code,1);self.assertNotIn("Traceback",err);self.assertIn("credentials",err.lower())

    def test_empty_or_truncated_provider_text_cannot_claim_success(self):
        for text,stop in [("","end_turn"),("partial","max_tokens")]:
            with self.subTest(text=text,stop=stop):
                client=Mock();client.converse_stream.return_value=reply(text,stop)
                code,out,err,_=self.cli(client)
                self.assertEqual(code,1);self.assertRegex(out,r"(?:in: 12 tok|input 12 tokens)");self.assertRegex(out,r"(?:out: 3 tok|output 3 tokens)")
                self.assertNotIn("Traceback",err);self.assertEqual(client.converse_stream.call_count,1)

if __name__=="__main__":unittest.main()

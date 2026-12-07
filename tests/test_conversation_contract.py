"""Independent C2 streaming, history and persistence checks; no inference."""
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import desk,model,session

class Events:
    def __init__(self,items):self.items=items;self.closed=0
    def __iter__(self):
        for item in self.items:
            if isinstance(item,Exception):raise item
            yield item
    def close(self):self.closed+=1


def delta(text):return {"contentBlockDelta":{"contentBlockIndex":0,"delta":{"text":text}}}
def ending():return [{"messageStop":{"stopReason":"end_turn"}},{"metadata":{"usage":{"inputTokens":10,"outputTokens":2}}}]

class Contracts(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory();self.addCleanup(self.folder.cleanup)
        self.path=Path(self.folder.name)
        self.env=patch.dict(os.environ,{"DESK_AWS_ACCOUNT":"original","DESK_MODEL":"synthetic-model","DESK_MAX_TOKENS":"4000","DESK_HISTORY_TOKENS":"60","DESK_SIMULATE":""})
        self.env.start();self.addCleanup(self.env.stop)
        save=patch.object(session,"SAVE_DIR",str(self.path));save.start();self.addCleanup(save.stop)
        for name in ["boto3.client","boto3.session.Session.client"]:
            guard=patch(name,side_effect=AssertionError("NO PROVIDER"));guard.start();self.addCleanup(guard.stop)

    def chat(self,inputs,stream):
        out=io.StringIO();err=io.StringIO();commands=iter(inputs);outcomes=iter(stream);client=Mock()
        def native(**kwargs):
            result=next(outcomes)
            if isinstance(result,Exception):raise result
            text,usage,_,_,_,stop=result
            return {"stream":Events([{"messageStart":{"role":"assistant"}},delta(text),{"contentBlockStop":{"contentBlockIndex":0}},{"messageStop":{"stopReason":stop}},{"metadata":{"usage":usage}}])}
        client.converse_stream.side_effect=native
        with patch("chat_commands.chat_reader",return_value=lambda *a:next(commands)),patch.object(desk.ui,"enabled",return_value=False),patch.object(desk,"make_client",return_value=client),contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
            desk.cmd_chat(desk.build_parser().parse_args(['chat','--direct','--model','synthetic-model']))
        return out.getvalue(),err.getvalue()

    def test_failed_turn_restores_history_removed_by_sliding_window(self):
        good=lambda text:(text,{"inputTokens":10,"outputTokens":2},1,.1,1,"end_turn")
        self.chat(["Pinned name", "Earlier detail "+"a"*90,"Failing request "+"z"*400,"/save rollback","/exit"],
                  [good("Pinned reply"),good("Earlier accepted reply"),model.DeskError("synthetic failure")])
        saved=session.load_session("rollback")
        self.assertEqual(len(saved["messages"]),4)
        self.assertIn("Earlier detail",saved["messages"][2]["content"][0]["text"])
        self.assertEqual(saved["total_in"],20)

    def test_truncated_draft_is_visible_as_rejected_and_not_saved(self):
        out,err=self.chat(["Synthetic question","/save rejected","/exit"],[("partial",{"inputTokens":10,"outputTokens":2},1,.1,1,"max_tokens")])
        self.assertEqual(session.load_session("rejected")["messages"],[])
        self.assertRegex((out+err).lower(), r"reject|not saved")

    def test_incomplete_stream_is_rejected_and_closed(self):
        events=Events([delta("draft")]);client=Mock();client.converse_stream.return_value={"stream":events}
        with self.assertRaises(model.DeskError):model.stream_model(client,"synthetic",[],None,100,"role",on_text=lambda x:None)
        self.assertEqual(events.closed,1)

    def test_visible_stream_progress_precedes_completion_and_closes(self):
        display=Mock()
        def sequence():
            yield delta("first ")
            display.write.assert_called_once_with("first ")
            yield delta("second")
            yield from ending()
        events=Events(sequence());client=Mock();client.converse_stream.return_value={"stream":events}
        result=model.stream_model(client,"synthetic",[],None,100,"role",on_text=display.write)
        self.assertEqual(result[0],"first second");self.assertEqual(result[1]["inputTokens"],10)
        self.assertEqual(events.closed,1)

    def test_mid_reply_failure_does_not_retry_and_closes(self):
        from botocore.exceptions import ReadTimeoutError
        events=Events([delta("draft"),ReadTimeoutError(endpoint_url="synthetic")]);client=Mock();client.converse_stream.return_value={"stream":events}
        with patch.object(model.time,"sleep") as sleep:
            with self.assertRaises(model.DeskError):model.stream_model(client,"synthetic",[],None,100,"role")
        self.assertEqual(client.converse_stream.call_count,1);sleep.assert_not_called();self.assertEqual(events.closed,1)

    def test_loaded_invalid_shape_cannot_replace_valid_state(self):
        for payload in [[],{"messages":[{}]}, {"messages":[{"role":"assistant","content":[{"text":"wrong role"}]}]}, {"messages":[],"total_in":-1}]:
            with self.subTest(payload=payload):
                (self.path/"bad.json").write_text(json.dumps(payload))
                with self.assertRaises(model.DeskError):session.load_session("bad")

    def test_atomic_save_failure_preserves_prior_session(self):
        state={"model":"synthetic","messages":[],"total_in":0,"total_out":0}
        session.save_session("safe",state);before=(self.path/"safe.json").read_bytes()
        changed={**state,"total_in":20}
        def interrupted_write(data,stream,**kwargs):
            stream.write('{"messages":')
            raise OSError("synthetic disk full during write")
        with patch.object(session.json,"dump",side_effect=interrupted_write):
            with self.assertRaises(model.DeskError):session.save_session("safe",changed)
        self.assertEqual((self.path/"safe.json").read_bytes(),before)

    def test_reset_save_load_exit_are_provider_lazy(self):
        commands=iter(["/save local","/load local","/reset","/exit"])
        with patch("chat_commands.chat_reader",return_value=lambda *a:next(commands)),patch.object(desk.ui,"enabled",return_value=False),patch.object(desk,"make_client",side_effect=AssertionError("LOCAL COMMAND CREATED CLIENT")),contextlib.redirect_stdout(io.StringIO()):
            desk.cmd_chat(desk.build_parser().parse_args(['chat','--direct','--model','synthetic-model']))
        self.assertEqual(session.load_session("local")["messages"],[])

if __name__=="__main__":unittest.main()

"""Actual C2 subprocess terminal persistence and producer-gated streaming."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT=Path(__file__).resolve().parents[1]
CHILD=r"""
from pathlib import Path
import os,sys,time
sys.path.insert(0,str(Path.cwd()/"src"))
import desk,session
folder=Path(os.environ["REVIEW_RUNTIME"])
session.SAVE_DIR=str(folder/"save")
class Events:
    def __iter__(self):
        yield {"messageStart":{"role":"assistant"}}
        yield {"contentBlockDelta":{"contentBlockIndex":0,"delta":{"text":"STREAM_FIRST"}}}
        deadline=time.monotonic()+8
        while not (folder/"release").exists():
            if time.monotonic()>deadline:raise RuntimeError("Consumer did not observe first delta")
            time.sleep(.01)
        yield {"contentBlockDelta":{"contentBlockIndex":0,"delta":{"text":"_SECOND"}}}
        yield {"contentBlockStop":{"contentBlockIndex":0}}
        yield {"messageStop":{"stopReason":"end_turn"}}
        yield {"metadata":{"usage":{"inputTokens":10,"outputTokens":2}}}
    def close(self):(folder/"closed").write_text("closed")
class Client:
    def converse_stream(self,**kwargs):return {"stream":Events()}
desk.make_client=lambda *a,**k:Client()
raise SystemExit(desk.main(["chat","--direct","--model","synthetic"]))
"""

class TerminalAcceptance(unittest.TestCase):
    def test_delta_is_visible_before_sender_finishes_and_saved_session_continues(self):
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory);env={k:os.environ[k] for k in ['SYSTEMROOT','WINDIR','PATH','TEMP','TMP'] if k in os.environ}
            env.update(DESK_AWS_ACCOUNT='original',REVIEW_RUNTIME=str(folder),DESK_MAX_TOKENS='200',DESK_HISTORY_TOKENS='6000',DESK_SIMULATE='',AWS_EC2_METADATA_DISABLED='true')
            process=subprocess.Popen([sys.executable,'-B','-X','utf8','-c',CHILD],cwd=ROOT,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',bufsize=1)
            output=[];visible=threading.Event()
            def consume():
                while True:
                    character=process.stdout.read(1)
                    if not character:break
                    output.append(character)
                    if 'STREAM_FIRST' in ''.join(output):visible.set()
            reader=threading.Thread(target=consume,daemon=True);reader.start()
            try:
                process.stdin.write('Synthetic streaming question\n/save terminal\n/reset\n/load terminal\n/exit\n');process.stdin.close()
                self.assertTrue(visible.wait(10),'first delta was buffered or CLI failed: '+''.join(output))
                self.assertIsNone(process.poll());self.assertFalse((folder/'release').exists())
                (folder/'release').write_text('continue')
                process.wait(timeout=10);reader.join(timeout=3);errors=process.stderr.read()
                self.assertEqual(process.returncode,0,errors);self.assertTrue((folder/'closed').exists())
                saved=json.loads((folder/'save/terminal.json').read_text(encoding='utf-8'))
                self.assertEqual(len(saved['messages']),2);self.assertEqual(saved['messages'][1]['content'][0]['text'],'STREAM_FIRST_SECOND')
                self.assertEqual((saved['total_in'],saved['total_out']),(10,2))
                self.assertIn("loaded 'terminal'",''.join(output))
            finally:
                if process.poll() is None:process.kill();process.wait(timeout=3)
                process.stdout.close();process.stderr.close()

if __name__=='__main__':unittest.main()

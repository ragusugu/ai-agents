"""Pure release contract safety; this is also a real offline CI gate input."""
from pathlib import Path
import sys
import unittest
from pydantic import ValidationError
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'src'))
from production.releases import ReleaseConfig,policy_digest


class ReleaseContract(unittest.TestCase):
    def test_current_route_and_bounded_generation_are_closed(self):
        self.assertEqual(ReleaseConfig().model,'us.moonshotai.kimi-k3.1')
        for value in [{'model':'another-model'},{'output_tokens':0},{'output_tokens':True},
                      {'context_threshold':100000},{'allow_send':True},{'tenant':'forged'}]:
            with self.subTest(value=value),self.assertRaises(ValidationError):ReleaseConfig.model_validate(value)
    def test_host_policy_is_a_digest_not_releasable_configuration(self):
        first=policy_digest();self.assertEqual(first,policy_digest());self.assertRegex(first,r'^[0-9a-f]{64}$')
        with self.assertRaises(ValidationError):ReleaseConfig.model_validate({'guardrails':False})
        import tempfile
        from unittest.mock import patch
        import production.releases as releases
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in ('AGENTS.md','requirements.txt',*('tests/'+n for n in releases.GATE_TESTS),'skills/shared/schema.json','src/core.py'):
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text('fixture')
            with patch.object(releases,'ROOT',root):
                before=policy_digest();(root/'skills/shared/schema.json').write_text('changed schema')
                schema=policy_digest();self.assertNotEqual(before,schema)
                (root/'src/new_capability.py').write_text('new code');self.assertNotEqual(schema,policy_digest())

    def test_release_configuration_cannot_persist_credential_like_prompts(self):
        with self.assertRaises(ValidationError):ReleaseConfig(prompt_suffix='api_key=synthetic-forbidden-value')

    def test_concurrent_integrity_reads_coalesce_but_later_reads_are_fresh(self):
        from concurrent.futures import ThreadPoolExecutor
        import threading
        from unittest.mock import patch
        import production.releases as releases
        started=threading.Event();release=threading.Event();joined=threading.Event();calls=[];followers=[];lock=threading.Lock()
        from concurrent.futures import Future
        class ObservedFuture(Future):
            def result(self,*args,**kwargs):
                with lock:
                    followers.append(1)
                    if len(followers)==7:joined.set()
                return super().result(*args,**kwargs)
        def read():
            calls.append(1);started.set();self.assertTrue(release.wait(5));return 'snapshot-'+str(len(calls))
        with patch.object(releases,'_read_policy_digest',side_effect=read),patch.object(releases,'Future',ObservedFuture):
            with ThreadPoolExecutor(max_workers=8) as pool:
                first=pool.submit(policy_digest);self.assertTrue(started.wait(5))
                others=[pool.submit(policy_digest) for _ in range(7)]
                self.assertTrue(joined.wait(5));release.set()
                self.assertEqual([first.result()]+[f.result() for f in others],['snapshot-1']*8)
            self.assertEqual(policy_digest(),'snapshot-2');self.assertEqual(len(calls),2)


if __name__=='__main__':unittest.main()

from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from support import ROOT,Fixture,call,response,transport,policy
from agent_loop.engine import run
from agent_loop.limits import Limits
from context_engineering.artifacts import atomic_write,encode
from harness.journal import Journal
from harness.policy import Policy
from harness.runtime import HarnessRegistry,Verifier
from harness.sandbox import Sandbox
from harness.skills import Skills
from model import DeskError
from tool_calling.activity import execute_with_progress


class HarnessTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(dir=ROOT/'.desk');self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name);self.journal=Journal(self.folder/'sessions')
        self.fixture=Fixture(self.folder/'fixture')
        self.refs=self.folder/'orders.json';atomic_write(self.refs,encode({'orders':[{'id':'MS-91001'}]}))
        self.addCleanup(patch.stopall)
        patch('boto3.client',side_effect=AssertionError('NO PROVIDER')).start()
        patch('boto3.session.Session.client',side_effect=AssertionError('NO PROVIDER')).start()

    def registry(self,mode='auto',**kwargs):
        return HarnessRegistry(self.fixture,self.journal,Policy(policy(mode)),Skills(ROOT/'skills'),
            Sandbox(self.folder/'work',None), 'C10 test instructions',Verifier(self.refs,self.fixture.folder,False),**kwargs)

    def run(self,*args,**kwargs):
        # unittest calls run(result); retain the normal test runner method.
        return super().run(*args,**kwargs)

    def execute_run(self,registry,*items,state=None,steps=8,progress=None):
        return run('Synthetic refund task',client=None,model='us.moonshotai.kimi-k3.1',limits=Limits(steps,60,10000),
            registry=registry,transport=transport(*items),resume_state=state,progress=progress)

    def test_policy_modes_thresholds_invalid_numbers_unknown_and_overlap(self):
        p=Policy(policy())
        for value,expected in [('5000','allow'),('5000.01','ask'),('10000','ask'),('10000.01','deny'),('NaN','deny'),('Infinity','deny'),(True,'deny'),(5000.01,'deny')]:
            self.assertEqual(p.decide(call('fixture__refund',{'amount':value})),expected)
        self.assertEqual(Policy(policy('read-only')).decide(call('fixture__cleanup_orders')),'deny')
        self.assertEqual(Policy(policy('ask-on-write')).decide(call('fixture__cleanup_orders')),'ask')
        self.assertEqual(p.decide(call('unknown__send')),'deny')
        value=policy();value['tools']['fixture*']={'effect':'read','decision':'allow'};value['tools']['*orders']={'effect':'read','decision':'allow'}
        value['tools'].pop('fixture__cleanup_orders')
        self.assertEqual(Policy(value).decide(call('fixture__cleanup_orders')),'deny')

    def test_cleanup_permission_gate_has_no_effect(self):
        with self.journal.exclusive():
            result=self.registry('read-only').execute(call('fixture__cleanup_orders'))
            self.assertFalse(result['toolResult']['content'][0]['json']['ok'])
        self.assertEqual(json.loads(self.fixture.path.read_text()),[])

    def test_delayed_approval_suspends_and_resumes_same_native_response_and_budget(self):
        activity = []
        with self.journal.exclusive():
            registry=self.registry()
            first=self.execute_run(registry,response(call('fixture__refund',{'order_id':'MS-91001','amount':'6000'},'refund_1')),progress=activity.append)
            self.assertFalse(first['accepted']);self.assertEqual(first['status'],'waiting_approval')
            self.assertEqual(json.loads(self.fixture.path.read_text()),[])
            self.assertEqual([event['status'] for event in activity if 'status' in event], ['running', 'waiting_approval'])
            saved=self.journal.checkpoint()
        with self.journal.exclusive():
            self.journal.decide(first['approval_request'],'approve','manager_simulated')
            second=self.execute_run(self.registry(),response(call('harness_verify',identifier='verify_1')),response(),state=saved)
        self.assertTrue(second['accepted']);self.assertEqual(second['model_attempts_reserved'],3)
        self.assertEqual(second['usage']['outputTokens'],30)
        self.assertEqual(len(json.loads(self.fixture.path.read_text())),1)

    def test_approval_is_bound_to_arguments_and_cannot_be_overwritten(self):
        with self.journal.exclusive():
            a=call('fixture__refund',{'amount':'6000'},'a')
            request,_=self.journal.approval(a,'policy')
            self.journal.decide(request,'approve','manager')
            with self.assertRaises(DeskError):self.journal.decide(request,'deny','manager')
            other=deepcopy(a);other['input']['amount']='7000'
            _,answer=self.journal.approval(other,'policy');self.assertIsNone(answer)

    def test_completed_effect_replayed_but_uncertain_effect_never_retried(self):
        activity = []
        with self.journal.exclusive():
            registry=self.registry();native=call('fixture__refund',{'amount':'100','order_id':'MS-91001'})
            first=execute_with_progress(registry,native,activity.append)
            self.assertEqual(execute_with_progress(registry,native,activity.append),first)
            self.assertEqual(len(json.loads(self.fixture.path.read_text())),1)
            self.assertEqual([event['status'] for event in activity], ['running', 'completed', 'running', 'reused'])
            pending=call('fixture__refund',{'amount':'100'},'unknown')
            from harness.journal import digest
            self.journal.append('tool_intent',call_id='unknown',call_sha256=digest(pending),tool=pending['name'])
            with self.assertRaisesRegex(DeskError,'Uncertain'):registry.execute(pending)

    def test_pre_hook_modification_rechecks_permission_and_post_failure_not_bypassed(self):
        def mutate(native):native['input']['amount']='20000';return native
        with self.journal.exclusive():
            native=call('fixture__refund',{'amount':'100'})
            self.assertFalse(self.registry(pre_hooks=[mutate]).execute(native)['toolResult']['content'][0]['json']['ok'])
            self.assertEqual(json.loads(self.fixture.path.read_text()),[])
            registry=self.registry(post_hooks=[lambda *args:None])
            for _ in range(2):
                with self.assertRaisesRegex(DeskError,'Post-tool'):registry.execute(native)
            self.assertEqual(len(json.loads(self.fixture.path.read_text())),1)

    def test_missing_self_check_stale_check_and_unknown_order_reject_final(self):
        with self.journal.exclusive():
            registry=self.registry()
            self.assertFalse(self.execute_run(registry,response())['accepted'])
            registry.execute(call('harness_verify',identifier='verify'))
            registry.execute(call('fixture__refund',{'amount':'100'},'write'))
            with self.assertRaisesRegex(DeskError,'stale'):registry.validate_final('Done')
            atomic_write(self.fixture.folder/'draft-bogus.json',encode({'order_id':'MS-99999','body':'MS-99999'}))
            result=registry.execute(call('harness_verify',identifier='badverify'))
            self.assertFalse(result['toolResult']['content'][0]['json']['ok'])

    def test_valid_artifact_rechecked_on_stop_and_mutation_rejected(self):
        with self.journal.exclusive():
            path=self.fixture.folder/'draft-one.json'
            atomic_write(path,encode({'order_id':'MS-91001','body':'Order MS-91001 local draft'}))
            registry=self.registry();registry.execute(call('harness_verify'))
            registry.validate_final('Draft ready')
            atomic_write(path,encode({'order_id':'MS-91001','body':'changed MS-91001'}))
            with self.assertRaisesRegex(DeskError,'changed'):registry.validate_final('Draft ready')

    def test_dependencies_block_notice_before_refund_even_in_auto_mode(self):
        with self.journal.exclusive():
            result=self.registry().execute(call('fixture__draft_notice'))
            self.assertEqual(result['toolResult']['content'][0]['json']['error']['code'],'required_prior_operation_missing')
        self.assertEqual(json.loads(self.fixture.path.read_text()),[])

    def test_journal_binding_tampering_partial_record_and_concurrent_lock(self):
        with self.journal.exclusive():
            self.journal.bind({'fixed':1})
            with self.assertRaises(DeskError):self.journal.bind({'fixed':2})
            other=Journal(self.folder/'sessions',self.journal.id)
            with self.assertRaises(DeskError):
                with other.exclusive():pass
        raw=self.journal.path.read_bytes();self.journal.path.write_bytes(raw.replace(b'fixed',b'wrong'))
        with self.assertRaisesRegex(DeskError,'integrity'):self.journal.read()
        self.journal.path.write_bytes(raw+b'{')
        with self.assertRaisesRegex(DeskError,'Interrupted'):self.journal.read()

    def test_skill_discovery_does_not_include_body_and_delete_removes_execution(self):
        import shutil
        root=self.folder/'skills';shutil.copytree(ROOT/'skills/delay-apology',root/'delay-apology')
        skills=Skills(root)
        self.assertNotIn('Run the folder script',skills.descriptions())
        self.assertIn('Run the folder script',skills.load('delay-apology')['body'])
        shutil.rmtree(root/'delay-apology')
        self.assertEqual(skills.discover(),{})
        with self.assertRaises(DeskError):skills.run('delay-apology',{},None)

    def test_sandbox_fixed_isolation_flags_and_no_host_fallback(self):
        sandbox=Sandbox(self.folder/'work','sha256:'+'a'*64);sandbox.executable='docker'
        command=sandbox.command('desk-c10-'+'b'*32)
        self.assertEqual(command.count('--mount'),1)
        for word in ['none','--read-only','ALL','no-new-privileges','65534:65534','never']:self.assertIn(word,command)
        self.assertNotIn('--privileged',command);self.assertNotIn('DOCKER_HOST',sandbox.environment())
        sandbox.executable=None
        with self.assertRaises(DeskError):sandbox.execute('print(1)')

    def test_on_stop_hook_block_prevents_acceptance(self):
        with self.journal.exclusive():
            result=self.execute_run(self.registry(stop_hooks=[lambda result:False]),
                response(call('harness_verify')),response())
            self.assertFalse(result['accepted']);self.assertIn('On-stop',result['stop_reason'])

    def test_checkpoint_excludes_private_reasoning_and_restores_full_native_ids(self):
        with self.journal.exclusive():
            registry=self.registry();reply=response(call('fixture__refund',{'amount':'6000'},'native_exact'))
            reply['message']['content'].insert(0,{'reasoningContent':{'reasoningText':{'text':'PRIVATE_DO_NOT_LOG','signature':'secret'}}})
            self.execute_run(registry,reply)
            saved=self.journal.checkpoint()
        self.assertNotIn('PRIVATE_DO_NOT_LOG',self.journal.path.read_text())
        self.assertEqual(saved['queued_response']['message']['content'][0]['toolUse']['toolUseId'],'native_exact')

    def test_stop_hook_cannot_upgrade_failed_run(self):
        def upgrade(result):result['accepted']=True;result['text']='Forged success'
        with self.journal.exclusive():
            result=self.execute_run(self.registry(stop_hooks=[upgrade]),response())
        self.assertFalse(result['accepted']);self.assertIn('cannot turn',result['stop_reason'])

    def test_resume_final_response_at_last_budget_step_not_recharged(self):
        with self.journal.exclusive():
            registry=self.registry();registry.execute(call('harness_verify',identifier='preverify'))
            state={'messages':[{'role':'user','content':[{'text':'Synthetic refund task'}]}],
                'queued_response':response(),'usage':{'inputTokens':10,'outputTokens':10},'steps':1,
                'sdk_invocations':0,'tokens':20,'cost':'0','operations':[],'repeats':{},'seen_ids':[],
                'unknown_usage':False,'elapsed_s':0.1}
            result=self.execute_run(registry,state=state,steps=1)
        self.assertTrue(result['accepted']);self.assertEqual(result['model_attempts_reserved'],1)
        self.assertEqual(result['usage']['outputTokens'],10)

    def test_resumed_artifacts_keep_exact_handles_and_detect_tampering(self):
        from context_engineering.artifacts import Artifacts
        directory=self.folder/'context';store=Artifacts(directory)
        value=store.put({'price':'0.1000','unit':'kg','source_id':'shipping.md#2','date':None,'unicode':'₹'})
        restored=Artifacts.restore(directory)
        text=restored.read(value['handle'],length=2048)['text']
        self.assertEqual(json.loads(text),{'price':'0.1000','unit':'kg','source_id':'shipping.md#2','date':None,'unicode':'₹'})
        (directory/(value['handle']+'.json')).write_text('tampered')
        with self.assertRaisesRegex(DeskError,'integrity'):Artifacts.restore(directory)

    def test_actual_desk_mcp_and_approval_resume_entry_points(self):
        from contextlib import redirect_stdout
        import io
        from demo_cli import main
        with redirect_stdout(io.StringIO()):self.assertEqual(main(output_dir=self.folder/'cli-demo'),0)

    def test_unconfirmed_container_cleanup_is_rechecked_on_resume(self):
        from unittest.mock import Mock
        from harness.runtime import reap_interrupted
        name='desk-c10-'+'a'*32
        sandbox=Mock()
        rows=[{'event':'sandbox_started','container':name},
              {'event':'sandbox_finished','container':name,'cleanup':'cleanup_failed_inspect_container'}]
        reap_interrupted(sandbox,rows)
        sandbox.reap.assert_called_once_with(name)
        sandbox.reap.reset_mock()
        rows.append({'event':'sandbox_recovered','container':name})
        reap_interrupted(sandbox,rows);sandbox.reap.assert_not_called()

    def test_approval_request_guidance_does_not_grant_or_execute_the_action(self):
        with self.journal.exclusive():
            registry=self.registry()
            self.assertIn('Plain text asking for approval creates no request',registry.system_prompt)
            native=call('fixture__refund',{'order_id':'MS-91001','amount':'6000'},'protected')
            with self.assertRaisesRegex(DeskError,'Approval pending'):registry.execute(native)
            self.assertEqual(json.loads(self.fixture.path.read_text()),[])
            self.assertEqual(sum(r['event']=='approval_requested' for r in self.journal.read()),1)
            self.assertFalse(any(r['event']=='approval_decision' for r in self.journal.read()))


if __name__=='__main__':unittest.main(verbosity=2)

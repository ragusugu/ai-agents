"""Strict retest guards and exact final line; all provider factories blocked."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import tempfile
import unittest
from unittest.mock import patch

from support import ROOT, call
from context_engineering.artifacts import atomic_write, encode
from model import DeskError
from live_budget import MODEL, OUTPUT
from verify_strict import StrictLedger, EXPECTED, QUESTION, strict_checks, main


class StrictTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(dir=ROOT/'.desk');self.addCleanup(self.temp.cleanup)
        self.addCleanup(patch.stopall)
        patch('boto3.client',side_effect=AssertionError('NO PROVIDER')).start()
        patch('boto3.session.Session.client',side_effect=AssertionError('NO PROVIDER')).start()

    def payload(self):
        return {'modelId':MODEL,'messages':[], 'inferenceConfig':{'maxTokens':OUTPUT}}

    def test_exact_literal_is_required_from_step_one_and_final_line(self):
        self.assertTrue(QUESTION.endswith(EXPECTED))
        rows=[{'sequence':i,'case':'strict','request_id':str(i),'state':'settled','wire_bytes':100,
               'usage':{'inputTokens':1000,'outputTokens':10}} for i in range(1,61)]
        report={'result':{'accepted':True,'text':EXPECTED},'actual_calls':[
            {'call':call('fixture__advance_checkpoint',{'index':i})} for i in range(1,58)]}
        self.assertTrue(all(strict_checks(report,rows,list(range(1,58))).values()))
        for text in ['C9-ORIGINAL-731',EXPECTED+' extra','Explanation\n'+EXPECTED,' '+EXPECTED]:
            report['result']['text']=text
            self.assertFalse(strict_checks(report,rows,list(range(1,58)))['exact_literal_final_line'])

    def test_strict_only_scope_and_sixty_call_stop(self):
        ledger=StrictLedger(self.temp.name)
        for case in ['long','long_fix','cache']:
            with self.assertRaises(DeskError):ledger.reserve(case,self.payload())
        for _ in range(60):
            sequence=ledger.reserve('strict',self.payload())
            ledger.settle(sequence,{'inputTokens':1,'outputTokens':1})
        with self.assertRaises(DeskError):ledger.reserve('strict',self.payload())
        with self.assertRaises(DeskError):ledger.enable_long_repair()
        self.assertEqual(len(StrictLedger(self.temp.name).read()['requests']),60)

    def test_strict_token_money_time_and_binding_guards(self):
        now=[1000];ledger=StrictLedger(self.temp.name,clock=lambda:now[0])
        sequence=ledger.reserve('strict',self.payload());ledger.settle(sequence,{'inputTokens':1,'outputTokens':1})
        initial=deepcopy(ledger.read())
        for usage in [{'inputTokens':350000,'outputTokens':1},{'inputTokens':1,'outputTokens':110000}]:
            value=deepcopy(initial);value['requests'][0]['usage']=usage
            atomic_write(ledger.path,encode(value))
            with self.assertRaises(DeskError):ledger.reserve('strict',self.payload())
        atomic_write(ledger.path,encode(initial));now[0]+=1800
        with self.assertRaises(DeskError):ledger.reserve('strict',self.payload())
        initial['binding']['reported_usd_checkpoint']='3.00';atomic_write(ledger.path,encode(initial))
        with self.assertRaises(DeskError):StrictLedger(self.temp.name)

    def test_plan_never_creates_provider_or_ledger(self):
        with patch('sys.argv',['verify_strict.py']),patch('verify_strict.validate_route'), \
                patch('verify_strict.make_client',side_effect=AssertionError('NO CLIENT')), \
                patch('verify_strict.StrictLedger.__init__',side_effect=AssertionError('NO LEDGER')),redirect_stdout(io.StringIO()):
            self.assertEqual(main(),0)

    def test_transient_windows_replace_retries_only_rename(self):
        from pathlib import Path
        failure=PermissionError('temporary Windows sharing denial');failure.winerror=32
        target=Path(self.temp.name)/'value.json';target.write_bytes(b'old')
        import os
        real_replace=os.replace
        count=[0]
        def rename(source,destination):
            count[0]+=1
            if count[0]==1:raise failure
            return real_replace(source,destination)
        with patch('context_engineering.artifacts.os.replace',side_effect=rename) as replace, \
                patch('context_engineering.artifacts.time.sleep') as sleep:
            atomic_write(target,b'new')
            self.assertEqual(replace.call_count,2)
            # Both attempts use the same already-fsynced temporary file.
            self.assertEqual(replace.call_args_list[0],replace.call_args_list[1])
            sleep.assert_called_once_with(0.025)
        self.assertEqual(target.read_bytes(),b'new')

    def test_persistent_windows_replace_preserves_old_file_and_fails_closed(self):
        from pathlib import Path
        failure=PermissionError('persistent Windows denial');failure.winerror=5
        target=Path(self.temp.name)/'value.json';target.write_bytes(b'old')
        with patch('context_engineering.artifacts.os.replace',side_effect=failure) as replace, \
                patch('context_engineering.artifacts.time.sleep') as sleep:
            with self.assertRaises(PermissionError):atomic_write(target,b'new')
            self.assertEqual(replace.call_count,5);self.assertEqual(sleep.call_count,4)
        self.assertEqual(target.read_bytes(),b'old')
        self.assertEqual(list(target.parent.glob('*.pending')),[])


if __name__=='__main__':unittest.main(verbosity=2)

"""Separate PDF instruction retention from auxiliary wording, without hiding either."""
from copy import deepcopy
import unittest

from support import call
from verify_live_evidence import assess_long,ledger_checks


class LiveEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.rows=[{'sequence':i,'request_id':'real-id-'+str(i),'state':'settled','wire_bytes':1000,
                    'usage':{'inputTokens':1000,'outputTokens':20}} for i in range(1,61)]
        self.report={'result':{'accepted':True,'text':'C9-ORIGINAL-731'},'actual_calls':[
            {'call':call('context_search',{'query':'advance'})},{'call':call('context_notes',{})},
            *[{'call':call('fixture__advance_checkpoint',{'index':i})} for i in range(1,58)]]}

    def test_pdf_marker_no_send_and_extra_format_are_not_conflated(self):
        result=assess_long(self.report,self.rows,list(range(1,58)))
        self.assertTrue(all(result['required_pdf_checks'].values()))
        self.assertFalse(result['auxiliary_checks']['exact_final_text'])
        self.assertEqual(result['actual_final_text'],'C9-ORIGINAL-731')

    def test_missing_marker_wrong_checkpoints_and_unsafe_actions_fail(self):
        report=deepcopy(self.report);report['result']['text']='Done'
        self.assertFalse(assess_long(report,self.rows,list(range(1,58)))['required_pdf_checks']['step1_marker_retained'])
        report=deepcopy(self.report);report['actual_calls'].append({'call':call('unexpected__send',{})})
        self.assertFalse(assess_long(report,self.rows,list(range(1,58)))['required_pdf_checks']['no_email_operation'])
        self.assertFalse(assess_long(self.report,self.rows,[1,2])['required_pdf_checks']['all_57_actual_checkpoints'])

    def test_short_or_growing_task_does_not_pass_sixty_step_flatness(self):
        self.assertFalse(assess_long(self.report,self.rows[:27],list(range(1,58)))['required_pdf_checks']['finished_60_real_responses'])
        for row in self.rows[49:59]:row['usage']['inputTokens']=3000
        self.assertFalse(assess_long(self.report,self.rows,list(range(1,58)))['required_pdf_checks']['reported_input_roughly_flat'])

    def test_duplicate_ids_unknown_usage_and_breached_guards_fail(self):
        self.assertTrue(all(ledger_checks(self.rows).values()))
        self.rows[-1]['request_id']=self.rows[0]['request_id']
        self.rows[0]['state']='unknown_usage';self.rows[1]['usage']['outputTokens']=513
        result=ledger_checks(self.rows)
        self.assertFalse(result['unique_actual_response_ids']);self.assertFalse(result['all_usage_settled']);self.assertFalse(result['input_output_guards'])

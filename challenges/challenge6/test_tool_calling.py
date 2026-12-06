"""Offline native SDK events + real local adapters; both network factories blocked."""

import contextlib
from contextlib import closing
import copy
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'src'))
import desk
import model
import presentation as ui
from model import DeskError
from tool_calling.backends import Backends, ToolError, calculate
from tool_calling.contracts import CatalogInput, Filters, tool_config
from tool_calling.registry import Registry
from tool_calling.round_trip import run
from agent_loop.tools import AgentBackends, AgentRegistry


class Events(list):
    closed = False
    def close(self): self.closed = True


def events(*calls, text=None, stop=None, reasoning=False):
    values = [{'messageStart': {'role': 'assistant'}}]
    index = 0
    if reasoning:
        for part in [{'text': 'private reasoning'}, {'signature': 'signature-original'}]:
            values.append({'contentBlockDelta': {'contentBlockIndex': index, 'delta': {'reasoningContent': part}}})
        values.append({'contentBlockStop': {'contentBlockIndex': index}}); index += 1
    if text is not None:
        values += [{'contentBlockDelta': {'contentBlockIndex': index, 'delta': {'text': text}}},
                   {'contentBlockStop': {'contentBlockIndex': index}}]
        index += 1
    for call in calls:
        raw = json.dumps(call.get('input', {}))
        values.append({'contentBlockStart': {'contentBlockIndex': index, 'start': {'toolUse': {'name': call['name'], 'toolUseId': call['toolUseId']}}}})
        for part in (raw[:len(raw)//2], raw[len(raw)//2:]):
            values.append({'contentBlockDelta': {'contentBlockIndex': index, 'delta': {'toolUse': {'input': part}}}})
        values.append({'contentBlockStop': {'contentBlockIndex': index}}); index += 1
    values += [{'messageStop': {'stopReason': stop or ('tool_use' if calls else 'end_turn')}},
               {'metadata': {'usage': {'inputTokens': 10, 'outputTokens': 5}}}]
    return Events(values)


def call(name='get_order', value=None, cid='call-1'):
    return {'name': name, 'toolUseId': cid, 'input': value if value is not None else {'order_id': 'MS-10422'}}


class Offline(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT/'.desk', ignore_cleanup_errors=True)
        self.folder = Path(self.temp.name)
        for target in ['boto3.client', 'boto3.session.Session.client']:
            guard = patch(target, side_effect=AssertionError('NO NETWORK IN OFFLINE TEST'))
            guard.start(); self.addCleanup(guard.stop)
        self.addCleanup(self.temp.cleanup)

    def registry(self, backend=None):
        return Registry(backends=backend, log_path=self.folder/'calls.jsonl')

    def client(self, *streams):
        client = Mock()
        client.converse_stream.side_effect = [{'stream': s} for s in streams]
        return client

    def invoke(self, *streams, registry=None, **kwargs):
        client = self.client(*streams)
        registry = registry if registry is not None else self.registry()
        return run('Test request', client=client, model='offline-kimi', registry=registry, **kwargs), client, registry


class ContractAndBackendTests(Offline):
    def test_all_five_schemas_strict_and_descriptions_present(self):
        tools = tool_config()['tools']
        self.assertEqual({v['toolSpec']['name'] for v in tools}, {'get_order','search_catalog','check_stock','calculate','search_policies'})
        for tool in tools:
            spec = tool['toolSpec']
            self.assertGreater(len(spec['description']), 70)
            self.assertFalse(spec['inputSchema']['json']['additionalProperties'])

    def test_safe_decimal_and_final_only_rounding(self):
        self.assertEqual(calculate('340 * 1875 * (1 - 12 / 100)')['result'], '561000.00')
        self.assertEqual(calculate('0.1 + 0.2')['result'], '0.3')
        self.assertEqual(calculate('1.005')['amount_2dp_half_up'], '1.01')
        self.assertEqual(calculate('-(2 + 3) / +2')['result'], '-2.5')
        self.assertIsNone(calculate('1')['currency'])

    def test_unsafe_or_excessive_calculations_reject(self):
        for expression in ['__import__("os")', '2**99', '1//2', '5%2', '1/0', '1e9', 'True', '1_000', '(1).real',
                           '1'*31, '('*30+'1'+')'*30, '+'.join(['1']*80), ' ']:
            with self.subTest(expression=expression), self.assertRaises(ToolError): calculate(expression)

    def fixture(self):
        source = self.folder/'data'; source.mkdir()
        with closing(sqlite3.connect(source/'orders.db')) as db, db:
            db.executescript('CREATE TABLE orders(order_id TEXT,customer TEXT,status TEXT,order_date TEXT,ship_date TEXT,delivered_date TEXT,carrier TEXT,total NUMERIC); CREATE TABLE order_items(line_id TEXT,order_id TEXT,sku TEXT,quantity INTEGER,unit_price NUMERIC,line_total NUMERIC);')
            db.execute('INSERT INTO orders VALUES(?,?,?,?,?,?,?,?)',('MS-10422','Fixture','Pending','2026-01-01',None,None,None,'18.50'))
            db.execute('INSERT INTO order_items VALUES(?,?,?,?,?,?)',('L1','MS-10422','MS-VLV-0200',1,'18.50','18.50'))
        (source/'catalog.csv').write_text('sku,name,category,unit_price,stock,specs\nMS-VLV-0200,Valve,Valves,18.50,12,Selling unit: EA\nMS-VLV-0201,Valve two,Valves,20.00,0,Selling unit: EA\n',encoding='utf-8')
        return source

    def test_real_sqlite_lookup_read_only_and_latest_source(self):
        source = self.fixture(); backend = Backends(data_dir=source)
        before = (source/'orders.db').read_bytes()
        value = backend.get_order('MS-10422')
        self.assertEqual(value['order']['status'], 'Pending')
        self.assertEqual(value['order']['total'], '18.50')
        self.assertEqual(len(value['items']), 1)
        self.assertEqual(before, (source/'orders.db').read_bytes())
        with closing(sqlite3.connect(source/'orders.db')) as db, db: db.execute("UPDATE orders SET status='Shipped'")
        self.assertEqual(backend.get_order('MS-10422')['order']['status'], 'Shipped')
        with self.assertRaises(ToolError): backend.get_order('MS-99999')

    def test_catalog_filters_limits_and_changed_stock(self):
        source = self.fixture(); backend = Backends(data_dir=source)
        value = backend.search_catalog('valve', Filters(limit=1))
        self.assertEqual((value['total_matches'],value['returned'],value['truncated'],value['source_rows']), (2,1,True,2))
        self.assertEqual(backend.search_catalog('valve', Filters(min_price='19', max_price='21', in_stock=True))['total_matches'],0)
        self.assertEqual(backend.search_catalog('valve', Filters(category='Valves', max_price='18.50'))['products'][0]['unit_price'],'18.50')
        self.assertEqual(backend.check_stock('MS-VLV-0201')['quantity'],0)
        path=source/'catalog.csv'; path.write_text(path.read_text().replace(',12,',',5,'),encoding='utf-8')
        self.assertEqual(backend.check_stock('MS-VLV-0200')['quantity'],5)
        with self.assertRaises(ToolError): backend.check_stock('MS-UNKNOWN-0000')

    def test_filters_reject_unsupported_types_and_ranges(self):
        for value in [{'limit':21},{'limit':True},{'brand':'invented'},{'min_price':'20','max_price':'10'},{'min_price':1.2}]:
            with self.subTest(value=value), self.assertRaises(ValueError): Filters.model_validate(value)

    def test_invalid_duplicate_catalog_not_silently_skipped(self):
        source=self.fixture(); path=source/'catalog.csv'
        path.write_text(path.read_text()+path.read_text().splitlines()[1]+'\n',encoding='utf-8')
        response=self.registry(Backends(data_dir=source)).execute(call('check_stock',{'sku':'MS-VLV-0200'}))
        self.assertEqual(response['toolResult']['status'],'error')

    def test_registry_errors_are_correlated_and_all_logged(self):
        registry=self.registry(Backends(data_dir=self.folder))
        for request in [call('unknown',{},'unknown-id'),call(value={'order_id':'bad'}),call(value={'order_id':'MS-99999','extra':True})]:
            result=registry.execute(request)['toolResult']
            self.assertEqual(result['toolUseId'],request['toolUseId']); self.assertEqual(result['status'],'error')
        self.assertEqual(len(registry.records),6)
        self.assertEqual(len(registry.log_path.read_text().splitlines()),6)

    def test_missing_data_and_backend_failure_do_not_crash(self):
        registry=self.registry(Backends(data_dir=self.folder))
        self.assertEqual(registry.execute(call())['toolResult']['status'],'error')
        backend=Mock(); backend.policy_chunks=[]; backend.get_order.side_effect=RuntimeError('SECRET-INTERNAL')
        result=self.registry(backend).execute(call())
        self.assertNotIn('SECRET-INTERNAL',json.dumps(result))

    def test_result_is_valid_sdk_document_with_tuple_trace_normalized(self):
        from botocore.session import get_session
        from botocore.validate import validate_parameters
        backend=Mock();backend.policy_chunks=[]
        backend.search_policies.return_value={'trace':{'dense':[('returns.md#1',.75)]},'passages':[]}
        value=self.registry(backend).execute(call('search_policies',{'query':'returns'}))['toolResult']
        self.assertEqual(value['content'][0]['json']['data']['trace']['dense'],[['returns.md#1',.75]])
        validate_parameters(value,get_session().get_service_model('bedrock-runtime').shape_for('ToolResultBlock'))

    def test_non_json_result_becomes_structured_error(self):
        backend=Mock();backend.get_order.return_value={'value':float('nan')}
        value=self.registry(backend).execute(call())['toolResult']
        self.assertEqual(value['status'],'error')
        self.assertEqual(value['content'][0]['json']['error']['code'],'invalid_result')

    def test_audit_failure_prevents_execution(self):
        backend=Mock(); registry=self.registry(backend)
        with patch.object(Path,'open',side_effect=OSError('locked')),self.assertRaises(DeskError): registry.execute(call())
        backend.get_order.assert_not_called()

    def test_result_log_failure_stops_before_synthesis(self):
        registry=self.registry()
        original=registry.record
        def record(event):
            if event['event']=='result':raise DeskError('Tool audit log could not be persisted.')
            return original(event)
        client=self.client(events(call('calculate',{'expression':'2+2'})))
        with patch.object(registry,'record',side_effect=record),self.assertRaisesRegex(DeskError,'audit log'):
            run('Calculate 2+2',client=client,model='offline',registry=registry)
        self.assertEqual(client.converse_stream.call_count,1)

    def test_policy_adapter_has_no_rewrite_and_retains_evidence(self):
        from advanced_rag.retrieval import RetrievalResult
        from naive_rag.retrieval import RetrievedChunk
        chunk=RetrievedChunk('shipping.md#1','shipping.md',1,.5,'Source policy')
        retrieve=Mock(return_value=RetrievalResult([chunk],{'snapshot':'local'},{}))
        backend=Backends(retriever=retrieve)
        value=backend.search_policies('current shipping policy')
        self.assertEqual(value['provider_calls'],0)
        self.assertEqual(backend.policy_chunks,[chunk])
        self.assertEqual(retrieve.call_args.kwargs,dict(db_dir=None,history=None,rewrite=False,policies_only=True))


class RoundTripTests(Offline):
    def test_two_tools_partial_failure_native_replay_and_usage(self):
        first=events(call('calculate',{'expression':'1+2'}),call(value={'order_id':'bad'},cid='call-2'),reasoning=True)
        final=events(text='Calculator result is 3; the order ID is invalid.')
        result,client,registry=self.invoke(first,final)
        second=client.converse_stream.call_args_list[1].kwargs
        self.assertEqual(len(client.converse_stream.call_args_list[0].kwargs['messages']),1)
        message=second['messages'][-2]
        self.assertEqual(message['content'][0]['reasoningContent']['reasoningText']['signature'],'signature-original')
        results=second['messages'][-1]['content']
        self.assertEqual([v['toolResult']['toolUseId'] for v in results],['call-1','call-2'])
        self.assertEqual([v['toolResult']['status'] for v in results],['success','error'])
        self.assertEqual(result['usage']['inputTokens'],20)
        self.assertEqual(len(registry.records),4)
        self.assertTrue(first.closed and final.closed)
        self.assertEqual(len(second['toolConfig']['tools']),5)

    def test_direct_clarification_one_request_no_tools(self):
        result,client,registry=self.invoke(events(text='Which order ID?'))
        self.assertEqual(client.converse_stream.call_count,1)
        self.assertFalse(registry.records)

    def test_second_round_blocked_logged_not_executed(self):
        registry=self.registry()
        with self.assertRaisesRegex(DeskError,'No second batch'):
            self.invoke(events(call('calculate',{'expression':'1'})),events(call('calculate',{'expression':'2'},'second')),registry=registry)
        self.assertEqual([r['event'] for r in registry.records],['requested','result','blocked_second_round'])

    def test_duplicate_ids_execute_nothing(self):
        registry=self.registry()
        with self.assertRaisesRegex(DeskError,'duplicate'):
            self.invoke(events(call(),call(cid='call-1')),registry=registry)
        self.assertFalse([r for r in registry.records if r['event']=='result'])

    def test_truncation_no_execution_stream_closes(self):
        stream=events(call(),stop='max_tokens'); registry=self.registry()
        with self.assertRaisesRegex(DeskError,'Incomplete'): self.invoke(stream,registry=registry)
        self.assertTrue(stream.closed)
        self.assertEqual([r['event'] for r in registry.records], ['rejected_protocol_call','provider_or_protocol_failure'])

    def test_missing_usage_or_block_stop_rejects(self):
        for stream in [Events(events(text='hello')[:-1]),Events([e for e in events(call()) if 'contentBlockStop' not in e])]:
            with self.subTest(stream=stream),self.assertRaises(DeskError): self.invoke(stream)
            self.assertTrue(stream.closed)

    def test_bad_json_and_stop_reason_rejects(self):
        stream=events(call())
        for event in stream:
            if 'contentBlockDelta' in event: event['contentBlockDelta']['delta']['toolUse']['input']='{'
        with self.assertRaisesRegex(DeskError,'Malformed tool JSON'): self.invoke(stream)
        with self.assertRaisesRegex(DeskError,'disagree'): self.invoke(events(call(),stop='end_turn'))

    def test_duplicate_json_keys_rejected_and_requested_call_logged(self):
        stream=events(call()); changed=False
        for event in stream:
            if 'contentBlockDelta' in event:
                event['contentBlockDelta']['delta']['toolUse']['input']='' if changed else '{"order_id":"MS-10422","order_id":"MS-99999"}'
                changed=True
        registry=self.registry()
        with self.assertRaisesRegex(DeskError,'Malformed tool JSON'): self.invoke(stream,registry=registry)
        self.assertEqual(registry.records[0]['event'],'rejected_protocol_call')
        self.assertFalse([r for r in registry.records if r['event']=='result'])

    def test_text_deltas_not_buffered_or_faked(self):
        output=[]
        result,_,_=self.invoke(events(call('calculate',{'expression':'1+2'}),text='Checking. '),events(text='Calculator result: 3.'),on_text=output.append)
        self.assertEqual(output,['Checking. ','Calculator result: 3.'])
        self.assertEqual(result['text'],'Calculator result: 3.')

    def test_provider_error_no_retry_or_fallback(self):
        client=Mock(); client.converse_stream.side_effect=model.EndpointConnectionError(endpoint_url='offline')
        with self.assertRaises(DeskError): run('Question',client=client,model='offline',registry=self.registry())
        self.assertEqual(client.converse_stream.call_count,1)

    def test_incorrect_stored_total_equation_is_rejected(self):
        with self.assertRaisesRegex(DeskError,'arithmetic validation failed'):
            self.invoke(events(call()),events(text='MS-FIT-0204: 164 × 5.57 = 867.81'))

    def test_correct_products_and_separate_discounted_fields_are_valid(self):
        for text in ['340 × 1875 = 637500', 'Quantity 164; base unit price 5.57; stored discounted line total 867.81.']:
            result,_,_=self.invoke(events(call()),events(text=text))
            self.assertEqual(result['text'],text)

    def test_product_guard_accepts_decimal_formatting_and_negative_numbers(self):
        for text in ['.5 × 4 = 2', '-.5 * 4 = -2', '−.5 × 4 = −2', '**340** × **1,875** = **637,500**', '1e3 × 2 = 2000']:
            with self.subTest(text=text):
                result,_,_=self.invoke(events(call()),events(text=text))
                self.assertEqual(result['text'],text)

    def test_product_guard_allows_explicit_final_half_up_rounding(self):
        for text in ['2.675 × 1 = 2.68 (rounded half-up to two decimal places)', '2.675 * 1 = 2.68 (rounded to 2dp)', '-2.675 * 1 = -2.68 (rounded half-up to 2 decimal places)']:
            with self.subTest(text=text):self.invoke(events(call()),events(text=text))
        with self.assertRaisesRegex(DeskError,'arithmetic validation'):
            self.invoke(events(call()),events(text='2.675 * 1 = 2.67 (rounded half-up to 2 decimal places)'))

    def test_product_guard_does_not_reject_explanation_of_false_equation(self):
        for text in ['The equation 164 × 5.57 = 867.81 is incorrect.', 'Do not use 164 * 5.57 = 867.81.', 'Stored line total: 867.81 after discount.']:
            with self.subTest(text=text):self.invoke(events(call()),events(text=text))

    def test_product_guard_rejects_actual_bold_sku_line_failure(self):
        with self.assertRaisesRegex(DeskError,'arithmetic validation'):
            self.invoke(events(call()),events(text='- MS-FIT-0204: **164** × **5.57** = **867.81**'))

    def test_policy_citations_validate_only_actual_returned_chunks(self):
        from advanced_rag.retrieval import RetrievalResult
        from naive_rag.retrieval import RetrievedChunk
        chunk=RetrievedChunk('shipping.md#1','shipping.md',1,.5,'Policy')
        for text,valid in [('Policy [shipping.md#1]',True),('Policy [unknown.md#1]',False),('Policy without citation',False)]:
            backend=Backends(retriever=Mock(return_value=RetrievalResult([chunk],{},{})))
            registry=self.registry(backend)
            streams=(events(call('search_policies',{'query':'shipping'})),events(text=text))
            if valid: self.invoke(*streams,registry=registry)
            else:
                with self.assertRaisesRegex(DeskError,'citation-format'): self.invoke(*streams,registry=registry)

    def test_history_preserves_original_question_and_excludes_current_duplicate(self):
        history=[{'role':'user','content':[{'text':'Earlier question'}]},{'role':'assistant','content':[{'text':'Earlier successful answer'}]}]
        original=copy.deepcopy(history)
        _,client,_=self.invoke(events(text='Clarify?'),history=history)
        sent=client.converse_stream.call_args.kwargs['messages']
        self.assertEqual(sent[:-1],history); self.assertEqual(len(sent),3); self.assertEqual(history,original)
        with self.assertRaises(DeskError): self.invoke(events(text='x'),history=history[:1])

    def test_interrupted_final_retains_only_real_completed_calls(self):
        client=self.client(events(call('calculate',{'expression':'2+2'})))
        client.converse_stream.side_effect=[{'stream':events(call('calculate',{'expression':'2+2'}))},KeyboardInterrupt()]
        registry=self.registry()
        with self.assertRaises(KeyboardInterrupt): run('Question',client=client,model='offline',registry=registry)
        self.assertEqual(len(registry.records),2)


class ApplicationTests(Offline):
    def test_real_shared_account_model_resolution_by_purpose(self):
        from configuration import get_model
        env={'DESK_AWS_ACCOUNT':'auto','DESK_CHAT_ACCOUNT':'original','DESK_TASK_ACCOUNT':'sugan',
             'DESK_MODEL':'offline-sonnet','DESK_SUGAN_MODEL':'offline-kimi','DESK_SUGAN_AWS_PROFILE':'default',
             'AWS_REGION':'us-east-1','DESK_SUGAN_AWS_REGION':'us-east-1'}
        with patch.dict(os.environ,env),patch('model.make_aws_session') as sessions:
            self.assertEqual(get_model(purpose='chat'),'offline-sonnet')
            self.assertEqual(get_model(purpose='task'),'offline-kimi')
            model.make_client(single_attempt=True,purpose='task')
            selected=sessions.call_args.args[0]
            self.assertEqual((selected.name,selected.profile,selected.model),('sugan','default','offline-kimi'))
            config=sessions.return_value.client.call_args.kwargs['config']
            self.assertEqual(config.retries['total_max_attempts'],1)
            model.make_client(purpose='chat')
            selected=sessions.call_args.args[0]
            self.assertEqual((selected.name,selected.profile,selected.model),('original',None,'offline-sonnet'))

    def test_tools_option_default_and_menu_unchanged(self):
        from chat_commands import command_catalog
        parser=desk.build_parser()
        self.assertFalse(parser.parse_args(['ask','question']).tools)
        self.assertTrue(parser.parse_args(['ask','question','--tools']).tools)
        self.assertEqual(len(command_catalog(parser)),8)

    def test_cli_real_dispatch_mock_provider_real_calculator(self):
        client=self.client(events(call('calculate',{'expression':'340*1875*(1-12/100)'})),events(text='Calculator total: 561000.00.'))
        registry=self.registry()
        with patch.object(ui,'enabled',return_value=False),patch.object(desk,'make_client',return_value=client) as factory,patch.object(desk,'get_model',return_value='offline-kimi'),patch('tool_calling.registry.Registry',return_value=registry),contextlib.redirect_stdout(io.StringIO()) as output:
            code,result=desk._dispatch_cli(['ask','What is the discount?','--tools','--debug'])
        self.assertEqual(code,0); self.assertEqual(result['provider_requests'],2)
        factory.assert_called_once_with(single_attempt=True,purpose='task')
        self.assertIn('561000.00',output.getvalue())

    def test_slash_inside_chat_and_success_persistence(self):
        client=self.client(events(call('calculate',{'expression':'2+2'})),events(text='Calculator result: 4.'))
        registry=self.registry()
        state=dict(model='sonnet-chat',messages=[],total_in=0,total_out=0,history_limit=64000)
        with patch.object(ui,'enabled',return_value=False),patch.object(desk,'make_client',return_value=client),patch.object(desk,'get_model',return_value='offline-kimi'),patch('tool_calling.registry.Registry',return_value=registry),contextlib.redirect_stdout(io.StringIO()):
            desk.handle_command('/ask --tools What is 2+2?',state)
        self.assertEqual(len(state['messages']),2)
        self.assertEqual(state['model'],'sonnet-chat')
        self.assertEqual(client.converse_stream.call_args.kwargs['modelId'],'offline-kimi')
        self.assertNotIn('toolUse',json.dumps(state))

    def test_rejected_answer_does_not_persist_and_is_visible(self):
        client=self.client(events(call('calculate',{'expression':'1'})),events(text='Fake policy [unknown.md#1]'))
        state=dict(model='sonnet',messages=[],total_in=0,total_out=0,history_limit=64000)
        with patch.object(ui,'enabled',return_value=False),patch.object(desk,'make_client',return_value=client),patch.object(desk,'get_model',return_value='offline-kimi'),patch('tool_calling.registry.Registry',return_value=self.registry()),contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()) as errors:
            desk.handle_command('/ask --tools calculate 1',state)
        self.assertFalse(state['messages']); self.assertIn('not saved',errors.getvalue())

    def test_default_ask_does_not_enter_tool_mode(self):
        from naive_rag.retrieval import RetrievedChunk
        args=desk.build_parser().parse_args(['ask','question','--no-rag'])
        with patch.object(desk,'cmd_tool_ask') as tools,patch.object(desk,'get_model',return_value='offline-kimi'),patch.object(desk,'make_client'),patch.object(desk,'stream_model',return_value=('Direct answer',{'inputTokens':1,'outputTokens':1},.1,.01,1,'end_turn')),patch.object(ui,'enabled',return_value=False),contextlib.redirect_stdout(io.StringIO()):
            result=desk.cmd_ask(args)
        tools.assert_not_called(); self.assertEqual(result['text'],'Direct answer')


class NaturalChatTests(Offline):
    def chat(self, lines, streams):
        client=self.client(*streams)
        registry=AgentRegistry(backends=AgentBackends(),log_path=self.folder/'calls.jsonl')
        inputs=iter([*lines,'/save natural','/exit'])
        output,errors=io.StringIO(),io.StringIO()
        with patch.object(ui,'enabled',return_value=False),patch('chat_commands.chat_reader',return_value=lambda _:next(inputs)),patch.object(desk,'make_client',return_value=client) as factory,patch('agent_loop.tools.AgentRegistry',return_value=registry),patch('session.SAVE_DIR',str(self.folder/'sessions')),contextlib.redirect_stdout(output),contextlib.redirect_stderr(errors):
            code,_=desk._dispatch_cli(['chat','--model','offline-sonnet'])
        saved=json.loads((self.folder/'sessions/natural.json').read_text(encoding='utf-8'))
        factory.assert_called_once_with(single_attempt=True,purpose='chat',request_timeout=120)
        return client,registry,saved,output.getvalue(),errors.getvalue()

    def test_plain_order_tool_request_no_flag_real_database(self):
        client,registry,saved,output,errors=self.chat(['Use the order tool to find MS-10422 status'],[events(call()),events(text='Database: MS-10422 is Delivered.')])
        self.assertEqual(client.converse_stream.call_args_list[1].kwargs['messages'][-1]['content'][0]['toolResult']['content'][0]['json']['data']['order']['status'],'Delivered')
        self.assertEqual(len(saved['messages']),2)
        self.assertEqual(saved['messages'][0]['content'][0]['text'],'Use the order tool to find MS-10422 status')
        self.assertEqual(client.converse_stream.call_count,2)
        self.assertTrue(all(c.kwargs['modelId']=='offline-sonnet' for c in client.converse_stream.call_args_list))
        from conversation_runtime import WORKFLOWS
        names=[tool['toolSpec']['name'] for tool in client.converse_stream.call_args_list[0].kwargs['toolConfig']['tools']]
        from guardrails.policy import READ_TOOLS
        from guardrails.registry import workflow_capabilities
        expected=(set(registry.definitions) & READ_TOOLS) | set(workflow_capabilities('Use the order tool to find MS-10422 status'))
        self.assertNotIn('draft_email',names)
        self.assertEqual(set(names),expected)
        self.assertEqual(len(names),len(set(names)), 'Native capability names must be unique.')
        self.assertNotIn('toolUse',json.dumps(saved));self.assertFalse(errors)

    def test_discount_natural_question_actual_calculator(self):
        client,registry,saved,_,_=self.chat(['What is a 12% discount on 340 units at 1875?'],[events(call('calculate',{'expression':'340*1875*(1-12/100)'})),events(text='Calculator total: 561000.00.')])
        self.assertEqual(client.converse_stream.call_args_list[1].kwargs['messages'][-1]['content'][0]['toolResult']['content'][0]['json']['data']['result'],'561000.00')
        self.assertIn('561000.00',saved['messages'][-1]['content'][0]['text'])

    def test_unknown_order_real_error_returned_to_model(self):
        client,registry,saved,_,_=self.chat(['Where is MS-99999?'],[events(call(value={'order_id':'MS-99999'})),events(text='No order was found for MS-99999.')])
        result=client.converse_stream.call_args_list[1].kwargs['messages'][-1]['content'][0]['toolResult']
        self.assertEqual(result['status'],'error')
        self.assertEqual(result['content'][0]['json']['error']['code'],'not_found')
        self.assertEqual(len(saved['messages']),2)

    def test_plain_two_tools_casual_followup_history_and_identity(self):
        client,registry,saved,_,_=self.chat(['Order MS-10422 and stock MS-VLV-0200?','Thanks!'],[events(call(),call('check_stock',{'sku':'MS-VLV-0200'},'stock-2')),events(text='Database Delivered; CSV stock 1873.'),events(text='You are welcome.')])
        self.assertEqual(len(saved['messages']),4)
        self.assertEqual(client.converse_stream.call_count,3)
        results=client.converse_stream.call_args_list[1].kwargs['messages'][-1]['content']
        self.assertEqual([r['toolResult']['toolUseId'] for r in results],['call-1','stock-2'])
        history=client.converse_stream.call_args_list[2].kwargs['messages']
        self.assertEqual([m['role'] for m in history],['user','assistant','user'])
        self.assertNotIn('toolUse',json.dumps(history))

    def test_casual_chat_one_request_zero_tool_execution(self):
        client,registry,saved,_,_=self.chat(['Hello!'],[events(text='Hello. How can I help?')])
        self.assertEqual(client.converse_stream.call_count,1)
        self.assertFalse(any(row['event']=='requested' for row in registry.records))
        self.assertEqual(len(saved['messages']),2)

    def test_plain_invalid_arguments_are_structured_errors(self):
        client,registry,saved,_,_=self.chat(['Find an order'],[events(call(value={'order_id':'invalid'})),events(text='Please provide an order ID such as MS-10422.')])
        self.assertEqual(client.converse_stream.call_args_list[1].kwargs['messages'][-1]['content'][0]['toolResult']['content'][0]['json']['error']['code'],'invalid_arguments')
        self.assertEqual(len(saved['messages']),2)

    def test_plain_failed_citation_not_saved(self):
        _,_,saved,_,errors=self.chat(['What is 1+1?'],[events(call('calculate',{'expression':'1+1'})),events(text='Invented policy [unknown.md#1]')])
        self.assertFalse(saved['messages']);self.assertIn('not saved',errors)

    def test_plain_interruption_no_success_or_duplicate_current_turn(self):
        stream=Events([{'contentBlockDelta':{'contentBlockIndex':0,'delta':{'text':'Partial draft'}}}])
        _,_,saved,_,errors=self.chat(['Order MS-10422?'],[events(call()),stream])
        self.assertFalse(saved['messages']);self.assertIn('not saved',errors)
        self.assertTrue(stream.closed)

    def test_keyboard_interrupt_during_plain_final_stream_not_saved(self):
        class Interrupted(Events):
            def __iter__(self):
                yield {'contentBlockDelta':{'contentBlockIndex':0,'delta':{'text':'Partial'}}}
                raise KeyboardInterrupt()
        stream=Interrupted()
        _,_,saved,_,errors=self.chat(['Order MS-10422?'],[events(call()),stream])
        self.assertFalse(saved['messages']);self.assertIn('interrupted',errors)
        self.assertTrue(stream.closed)

    def test_second_batch_in_plain_chat_uses_the_bounded_agent(self):
        client,registry,saved,_,errors=self.chat(['Check order then something dependent'],[
            events(call()),events(call('check_stock',{'sku':'MS-VLV-0200'},'dependent')),events(text='Delivered; stock 1873.')])
        self.assertEqual(len(saved['messages']),2);self.assertFalse(errors)
        self.assertEqual(client.converse_stream.call_count,3)
        self.assertEqual([r['tool'] for r in registry.records if r['event']=='requested'],['get_order','check_stock'])

    def test_ingest_selection_keeps_existing_workflow_dispatch(self):
        client=self.client(events(call('ingest_policies',{'source':'data/policies'},'ingest-1')))
        inputs=iter(['Please ingest data/policies','/exit'])
        with patch.object(ui,'enabled',return_value=False),patch('chat_commands.chat_reader',return_value=lambda _:next(inputs)),patch.object(desk,'make_client',return_value=client),patch.object(desk,'_execute_chat_workflow',return_value={'text':'Policy ingest fixture completed.','usage':{}}) as workflow,contextlib.redirect_stdout(io.StringIO()):
            desk.cmd_chat(desk.build_parser().parse_args(['chat','--model','offline-sonnet']))
        self.assertEqual(workflow.call_args.args[0]['name'],'ingest_policies')
        self.assertEqual(client.converse_stream.call_count,1)


class PolicyFilterTests(Offline):
    def test_policy_filter_precedes_dense_bm25_and_reranking(self):
        from challenges.challenge4.test_ingest import FakeEmbeddings
        from advanced_rag.ingest import ingest_sources
        from advanced_rag.retrieval import retrieve_advanced
        from advanced_rag.local_cross_encoder import PairScores
        from naive_rag.vector_store import PolicyStore
        source=self.folder/'policies'; source.mkdir()
        (source/'shipping.md').write_text('# Shipping\n\nEffective date: 2025-01-01\n\nShipping policy covers stock.',encoding='utf-8')
        catalog=self.folder/'catalog.csv'
        catalog.write_text('sku,name,category,unit_price,stock,specs\nMS-VLV-0200,Valve,Valves,18.50,12,EA\n',encoding='utf-8')
        db=self.folder/'index'; embedder=FakeEmbeddings()
        embedder.embed_query=lambda q: embedder.embed_documents([q])[0]
        scorer=Mock()
        scorer.score_pairs.side_effect=lambda q,p: PairScores(tuple(range(len(p))),(10,)*len(p),{'model':'test'})
        try:
            ingest_sources(source,db_dir=db,embedder=embedder)
            ingest_sources(catalog,kind='catalog',db_dir=db,embedder=embedder)
            result=retrieve_advanced('stock',db_dir=db,embedder=embedder,reranker=scorer,rewrite=False,policies_only=True)
            self.assertTrue(result.chunks)
            self.assertTrue(result.trace['policies_only'])
            for ranks in [result.trace['dense'],result.trace['bm25'],result.trace['rrf']]:
                self.assertTrue(all(not cid.startswith('catalog.csv#') for cid,_ in ranks))
            self.assertTrue(all(c.source_file=='shipping.md' for c in result.chunks))
        finally:
            if db.exists(): PolicyStore(db).client._system.stop()


if __name__=='__main__': unittest.main()

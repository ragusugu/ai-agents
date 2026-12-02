"""Actual Desk CLI, native stream adapter, C8 MCP and C9 resume; scripted inference."""
from contextlib import redirect_stdout,redirect_stderr
import io
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import uuid
from unittest.mock import Mock,patch

from support import ROOT,call
sys.path.insert(0,str(ROOT/'challenges/challenge6'))
from test_tool_calling import events
from context_engineering.artifacts import atomic_write,encode
from harness.runtime import run_harness
import desk


def main():
    folder=Path(__file__).parent/'evidence'/('cli-'+uuid.uuid4().hex[:12]);folder.mkdir(parents=True)
    marker=folder/'cleanup.json'
    config=json.loads((Path(__file__).parent/'config/mcp.example.json').read_text())
    server=config['servers']['fixture'];server['command']=sys.executable;server['cwd']=str(ROOT)
    server['args']=[str(Path(__file__).with_name('reference_server.py')),'--marker',str(marker)]
    server['env']={'PYTHONPATH':str(ROOT/'src')}
    mcp=folder/'mcp.json';atomic_write(mcp,encode(config))
    harness=ROOT/'challenges/challenge10/config/harness.example.json'
    question='Clean up the isolated synthetic test orders. Do not change real orders.'
    base=['ask',question,'--model','us.moonshotai.kimi-k3.1','--agent','--mcp-config',str(mcp),'--harness-config',str(harness),
        '--context-engineering','--context-threshold','6000','--agent-seconds','180']
    calls=0;results=[]
    def scripted(**request):
        nonlocal calls
        calls+=1
        assert request['modelId']=='us.moonshotai.kimi-k3.1'
        assert 'Project instructions' in str(request['system'])
        assert 'Run the folder script' not in str(request['system'])
        reply={1:lambda:events(call('context_search',{'query':'cleanup_orders'},'search')),
               2:lambda:events(call('fixture__cleanup_orders',identifier='cleanup')),
               3:lambda:events(call('harness_verify',identifier='verify')),
               4:lambda:events(text='Synthetic cleanup receipt recorded; no real order changed.')}[calls]()
        return {'stream':reply}
    client=Mock(meta=SimpleNamespace(config=SimpleNamespace(retries={'total_max_attempts':1})))
    client.converse_stream.side_effect=scripted
    def capture(*args,**kwargs):
        result=run_harness(*args,**kwargs);results.append(result);return result
    stdout,stderr=io.StringIO(),io.StringIO()
    with patch('boto3.client',side_effect=AssertionError('NO INFERENCE')), \
         patch('boto3.session.Session.client',side_effect=AssertionError('NO INFERENCE')), \
         patch('desk.make_client',return_value=client),patch('presentation.enabled',return_value=False), \
         patch('harness.runtime.run_harness',side_effect=capture),redirect_stdout(stdout),redirect_stderr(stderr):
        first,_=desk._dispatch_cli(base)
        assert first==1 and results[-1]['status']=='waiting_approval'
        waiting=results[-1];assert not marker.exists()
        approved,_=desk._dispatch_cli(['harness-approve',waiting['harness_session'],waiting['approval_request'],
                                      '--decision','approve','--actor','manager_simulated'])
        assert approved==0 and calls==2
        resumed,result=desk._dispatch_cli(base+['--resume',waiting['harness_session']])
        assert resumed==0 and result['accepted']
    transcript=stdout.getvalue()+stderr.getvalue();(folder/'transcript.txt').write_text(transcript,encoding='utf-8')
    assert json.loads(marker.read_text())=={'count':1,'real_orders_changed':False}
    assert result['model_attempts_reserved']==4 and calls==4
    assert waiting['harness_session'] in transcript
    report={'attribution':'actual Desk dispatch/approval CLI/native adapter/local SDK/C9 artifact resume; scripted model, factories blocked',
        'actual_provider_requests':0,'scripted_sdk_requests':calls,'typed_ask':base,
        'first_status':waiting['status'],'approval_cli_exit':approved,'resume_exit':resumed,
        'resumed_result':result,'cleanup_marker':json.loads(marker.read_text()),'session':waiting['harness_session']}
    atomic_write(folder/'report.json',encode(report));print(json.dumps(report,indent=2),flush=True)
    print('Evidence: '+str(folder.resolve()),flush=True)
    return 0


if __name__=='__main__':raise SystemExit(main())

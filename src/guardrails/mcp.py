"""Explicit MCP operator review pins; credentials are handles, never prompt data."""
import hashlib
import importlib.metadata
import json
import os
import sys
from pathlib import Path
from model import DeskError

ROOT=Path(__file__).resolve().parents[2]

def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def launch_pin(server):
    value={'transport':server.transport,'command':server.command,'args':server.args,'cwd':server.cwd,'url':server.url,
           'egress_domains':server.egress_domains,'env_hash':digest(server.env),'env_refs':server.env_refs,'bearer_env':server.bearer_env,'sdk':importlib.metadata.version('mcp')}
    if server.transport=='stdio':
        command=Path(server.command)
        if not command.is_file():raise DeskError('Reviewed MCP command must be an absolute executable file.')
        value['executable_sha256']=hashlib.sha256(command.read_bytes()).hexdigest()
        sources=[]
        if server.args[:2]==['-m','mcp_ops']:sources=sorted((ROOT/'src').rglob('*.py'))
        else:
            sources=[Path(a).resolve() for a in server.args if a.endswith('.py') and Path(a).is_file()]
            if not sources and len(server.args)>1 and server.args[0]=='-m':
                parts=server.args[1].split('.')
                if all(p.isidentifier() for p in parts):
                    for directory in [ROOT/'src',*[Path(p) for p in sys.path if p]]:
                        module=directory.joinpath(*parts)
                        if module.is_dir():sources=sorted(module.rglob('*.py'));break
                        if module.with_suffix('.py').is_file():sources=[module.with_suffix('.py')];break
        if not sources:raise DeskError('Stdio MCP requires reviewed Python sources; unknown package launcher denied.')
        value['source_hash']=digest([(str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p),hashlib.sha256(p.read_bytes()).hexdigest()) for p in sources])
    return digest(value)

def tool_pin(tool):return digest({k:tool.get(k) for k in ['name','description','inputSchema','outputSchema','annotations']})

def read_review(config):
    if not config.security_review:raise DeskError('MCP requires a reviewed security manifest before launch; use the documented review workflow.')
    try:
        result=json.loads(Path(config.security_review).read_text(encoding='utf-8'))
        if result['version']!=1 or result['operator_review']!='explicit-local-review':raise ValueError()
        return result
    except (OSError,KeyError,ValueError,TypeError) as exc:raise DeskError('Invalid MCP review manifest.') from exc

def verify_launch(config):
    review=read_review(config)
    for alias,server in config.servers.items():
        if not server.enabled:continue
        entry=review['servers'].get(alias)
        if not entry or entry['launch_pin']!=launch_pin(server):raise DeskError('MCP executable/config/package/source pin changed; review before launch.')
        if not server.allow_tools or set(server.allow_tools)!=set(entry['tools']):raise DeskError('MCP explicit allowed-tool set must match reviewed pins.')
        if server.prompt:raise DeskError('Automatic remote MCP prompts disabled; read them as untrusted data explicitly.')
    return review

def verify_discovery(config,discovery):
    review=verify_launch(config);allowed=set()
    for alias,item in discovery.items():
        pins=review['servers'][alias]['tools'];found={t['name']:t for t in item['tools']}
        for name,pin in pins.items():
            if name not in found or tool_pin(found[name])!=pin:raise DeskError('MCP tool schema/description/annotation pin changed; execution denied.')
            allowed.add(alias+'__'+name)
    return frozenset(allowed)

def create_review(config,discovery,allowed,path):
    """Only the explicit local operator review command calls this function."""
    servers={}
    for alias,server in config.servers.items():
        if not server.enabled:continue
        names=set(allowed.get(alias,[]));found={t['name']:t for t in discovery[alias]['tools']}
        if not names or not names<=found.keys():raise DeskError('Explicit reviewed read-tool names required.')
        if any(name in {'draft_email','send_email','refund','http_request','execute','shell'} for name in names):raise DeskError('Reader review cannot grant an effect tool.')
        server.allow_tools=sorted(names);server.prompt=None
        servers[alias]={'launch_pin':launch_pin(server),'tools':{name:tool_pin(found[name]) for name in sorted(names)},'credential_scope':'read-only; explicit server handle, no provider credentials'}
    value={'version':1,'operator_review':'explicit-local-review','servers':servers}
    Path(path).write_text(json.dumps(value,indent=2),encoding='utf-8');config.security_review=str(Path(path).resolve());return value

def child_environment(server,home):
    home=Path(home);home.mkdir(parents=True,exist_ok=True)
    allowed={'PATH','SYSTEMROOT','WINDIR','COMSPEC','PATHEXT','TEMP','TMP'}
    env={k:v for k,v in os.environ.items() if k.upper() in allowed}
    if any(k.upper().startswith(('AWS_','AZURE_','OPENAI_','ANTHROPIC_')) for k in server.env if k!='AWS_EC2_METADATA_DISABLED'):
        raise DeskError('Provider credentials/config cannot be forwarded to a tool reader.')
    env.update(server.env)
    env.update({'HOME':str(home),'USERPROFILE':str(home),'APPDATA':str(home/'appdata'),'LOCALAPPDATA':str(home/'localappdata'),
        'AWS_EC2_METADATA_DISABLED':'true','AWS_CONFIG_FILE':str(home/'absent-aws-config'),'AWS_SHARED_CREDENTIALS_FILE':str(home/'absent-aws-credentials')})
    # The SDK merges a safe default set, so override its home/config entries explicitly.
    return env

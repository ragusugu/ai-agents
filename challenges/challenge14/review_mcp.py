"""Explicit local operator MCP review after source inspection; no model involved."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'src'))
from guardrails.mcp import launch_pin,create_review
from mcp_client.config import load_config
from mcp_client.connections import Connections
p=argparse.ArgumentParser();p.add_argument('config');p.add_argument('--allow',action='append',default=[],help='Reviewed alias:read_tool, repeatable');p.add_argument('--confirm-source-pin',action='append',default=[],help='Exact alias:SHA printed by the read-only first step');p.add_argument('--output',required=True);a=p.parse_args()
config=load_config(a.config);pins={alias:launch_pin(server) for alias,server in config.servers.items() if server.enabled}
confirmed=dict(item.split(':',1) for item in a.confirm_source_pin)
if pins!=confirmed:
    print(json.dumps({'source_pins':pins,'action':'Inspect the pinned source/executable, then repeat with every exact --confirm-source-pin alias:SHA and explicit --allow alias:read_tool. No process was launched.'},indent=2));raise SystemExit(0)
allowed={}
for item in a.allow:
    alias,name=item.split(':',1);allowed.setdefault(alias,[]).append(name)
connection=Connections(config)
try:create_review(config,connection.discovery,allowed,a.output)
finally:connection.close()
output=Path(a.output).resolve();raw=config.model_dump(mode='json')
# Secret values remain referenced in the original operator config, not copied into a manifest or output.
print(json.dumps({'review_manifest':str(output),'allow_tools':{alias:server.allow_tools for alias,server in config.servers.items()},'config_change':'Set security_review to the manifest path, allow_tools to these names, and remove automatic remote prompts.'},indent=2))

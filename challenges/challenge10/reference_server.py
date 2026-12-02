"""Isolated C10 MCP probe; cleanup writes a marker, never deletes any order."""
import argparse
import json
from pathlib import Path
from mcp.server import MCPServer
from mcp_types import ToolAnnotations


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--marker',required=True);args=parser.parse_args()
    marker=Path(args.marker)
    app=MCPServer('c10-isolated-fixture')

    @app.tool(annotations=ToolAnnotations(read_only_hint=True,destructive_hint=False))
    def list_orders() -> dict:
        """Read isolated synthetic test order IDs; no canonical database access."""
        return {'orders':[{'id':'MS-91001','status':'test'}],'synthetic':True}

    @app.tool(annotations=ToolAnnotations(read_only_hint=False,destructive_hint=False))
    def cleanup_orders() -> dict:
        """Simulate approved cleanup by writing a local marker only. Never deletes/refunds/sends."""
        marker.parent.mkdir(parents=True,exist_ok=True)
        count=json.loads(marker.read_text())['count'] if marker.exists() else 0
        marker.write_text(json.dumps({'count':count+1,'real_orders_changed':False}),encoding='utf-8')
        return {'simulated_cleanup_receipt':count+1,'real_orders_changed':False}

    app.run()


if __name__=='__main__':main()

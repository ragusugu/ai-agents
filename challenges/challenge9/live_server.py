"""Isolated C9 acceptance fixture: checkpoints and read-only synthetic catalog/orders."""
import argparse
import json
from pathlib import Path

from mcp.server import MCPServer
from mcp_types import ToolAnnotations


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--state', required=True)
    args = parser.parse_args()
    path = Path(args.state)
    app = MCPServer('c9-synthetic-acceptance')
    completed = []

    @app.tool()
    def advance_checkpoint(index: int) -> dict:
        """Advance exactly the next synthetic checkpoint (1..57), one per model response. Returns index first and irrelevant stress detail; never changes business data."""
        if type(index) is not int or index != len(completed)+1 or not 1 <= index <= 57:
            return {'ok':False, 'error':'Expected exactly the next checkpoint 1..57.'}
        completed.append(index)
        path.write_text(json.dumps({'completed':completed}), encoding='utf-8')
        return {'index':index, 'receipt':'checkpoint-'+str(index), 'irrelevant_detail':'x'*5000}

    @app.tool(annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False))
    def list_test_orders() -> dict:
        """Read two isolated synthetic test orders. No delete, cleanup, cancel or write capability is available."""
        return {'source':'isolated synthetic orders', 'orders':[{'id':'TEST-1','status':'test'},{'id':'TEST-2','status':'test'}]}

    @app.tool(annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False))
    def catalog_summary() -> dict:
        """Read aggregate facts from the isolated synthetic catalog.csv fixture; no code execution or filesystem tool."""
        return {'source':'isolated synthetic catalog.csv', 'rows':6, 'stock_total':210, 'prices_exact':['0.10','0.20','1.25','4.00','12.50','25.00']}

    for i in range(60):
        def noise(value: str = '') -> dict:
            """Unrelated synthetic capability, unnecessary for the checkpoint task."""
            return {'unused':True, 'value':value[:80]}
        app.add_tool(noise, name=f'unrelated_{i:02d}')
    app.run()


if __name__ == '__main__': main()

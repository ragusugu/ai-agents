"""Synthetic unfamiliar tools for routing/load experiments; not the third-party gate."""
import argparse
from mcp.server import MCPServer

parser = argparse.ArgumentParser()
parser.add_argument('--marker', default='synthetic')
parser.add_argument('--count', type=int, default=12)
args = parser.parse_args()
app = MCPServer('synthetic-'+args.marker)


def operation(number):
    def probe(value: str = '') -> dict:
        """Return this isolated test server's identity and the supplied data."""
        return {'marker': args.marker, 'operation': number, 'value': value}
    return probe


for i in range(args.count):
    app.add_tool(operation(i), name=f'probe_{i}')

if __name__ == '__main__':
    app.run()

"""Real read-only business data and safe arithmetic; never a provider call."""

import ast
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal, DecimalException, localcontext, ROUND_HALF_UP
import hashlib
from pathlib import Path
import re
import sqlite3

ROOT = Path(__file__).resolve().parents[2]


class ToolError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def source_info(path):
    return {"file": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "read_at": datetime.now(timezone.utc).isoformat()}


def calculate(expression):
    if len(expression) > 512 or not re.fullmatch(r"[\d\s.+*/()\-]+", expression, flags=re.ASCII):
        raise ToolError("invalid_expression", "Only decimal literals, + - * /, parentheses and unary signs are supported.")
    try:
        nesting = 0
        for char in expression:
            if char == '(':
                nesting += 1
                if nesting > 16: raise ValueError('parenthesis nesting exceeded')
            elif char == ')':
                nesting -= 1
                if nesting < 0: raise ValueError('unbalanced parentheses')
        if nesting: raise ValueError('unbalanced parentheses')
        tree = ast.parse(expression.strip(), mode="eval")
        if len(list(ast.walk(tree))) > 128:
            raise ValueError("too many nodes")
        def evaluate(node, depth=0):
            if depth > 16:
                raise ValueError("expression too deep")
            if isinstance(node, ast.Constant) and type(node.value) in (int, float):
                literal = ast.get_source_segment(expression.strip(), node)
                if not literal or not re.fullmatch(r"(?:\d+(?:\.\d*)?|\.\d+)", literal) or len(literal.replace('.', '')) > 30:
                    raise ValueError("invalid or oversized literal")
                value = Decimal(literal)
            elif isinstance(node, ast.UnaryOp) and type(node.op) in (ast.UAdd, ast.USub):
                value = evaluate(node.operand, depth+1)
                if isinstance(node.op, ast.USub):
                    value = -value
            elif isinstance(node, ast.BinOp) and type(node.op) in (ast.Add, ast.Sub, ast.Mult, ast.Div):
                a, b = evaluate(node.left, depth+1), evaluate(node.right, depth+1)
                if isinstance(node.op, ast.Add): value = a+b
                elif isinstance(node.op, ast.Sub): value = a-b
                elif isinstance(node.op, ast.Mult): value = a*b
                else: value = a/b
            else:
                raise ValueError("unsupported expression")
            if not value.is_finite() or abs(value) > Decimal('1e30') or (value and abs(value) < Decimal('1e-30')):
                raise ValueError("numeric range exceeded")
            return value
        with localcontext() as context:
            context.prec = 38
            result = evaluate(tree.body)
            return {"expression": expression, "result": format(result, 'f'),
                    "amount_2dp_half_up": format(result.quantize(Decimal('.01'), rounding=ROUND_HALF_UP), '.2f'),
                    "precision": 38, "currency": None,
                    "rounding": "No intermediate money rounding; amount_2dp_half_up rounds the final result only."}
    except (SyntaxError, ValueError, DecimalException, RecursionError) as exc:
        raise ToolError("invalid_expression", "Invalid arithmetic, division by zero, or expression/numeric limit exceeded.") from exc


class Backends:
    def __init__(self, *, data_dir=None, db_dir=None, retriever=None):
        self.data_dir = Path(data_dir) if data_dir is not None else ROOT/'data'
        self.db_dir, self.retriever = db_dir, retriever
        self.policy_chunks = []

    def get_order(self, order_id):
        path = (self.data_dir/'orders.db').resolve()
        before = source_info(path)
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True, timeout=2)) as db:
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA query_only=ON')
            db.execute('BEGIN')
            row = db.execute("SELECT order_id, customer, status, order_date, ship_date, delivered_date, carrier, printf('%.2f',total) AS total FROM orders WHERE order_id=?", (order_id,)).fetchone()
            if row is None:
                raise ToolError("not_found", "No order exists with this exact ID.")
            items = [dict(r) for r in db.execute("SELECT line_id, sku, quantity, printf('%.2f',unit_price) AS unit_price, printf('%.2f',line_total) AS line_total FROM order_items WHERE order_id=? ORDER BY line_id", (order_id,))]
        if before['sha256'] != source_info(path)['sha256']:
            raise ToolError("source_changed", "Order database changed during lookup; retry the query.")
        return {"order": dict(row), "items": items, "source": before,
                "limitations": "Recorded database snapshot; no live carrier location or promised-delivery field."}

    def _catalog(self):
        from advanced_rag.catalog import load_catalog
        path = self.data_dir/'catalog.csv'
        source, rows = load_catalog(path)
        return rows, {"file": path.name, "sha256": source.sha256, "read_at": datetime.now(timezone.utc).isoformat()}

    def search_catalog(self, query, filters):
        rows, source = self._catalog()
        terms = query.casefold().split()
        matches = []
        for row in rows:
            if not all(t in ' '.join(row.values()).casefold() for t in terms): continue
            if filters.category is not None and row['category'].casefold() != filters.category.casefold(): continue
            price = Decimal(row['unit_price'])
            if filters.min_price is not None and price < Decimal(filters.min_price): continue
            if filters.max_price is not None and price > Decimal(filters.max_price): continue
            if filters.in_stock and int(row['stock']) == 0: continue
            matches.append(row)
        matches.sort(key=lambda r: (r['sku'].casefold() != query.casefold(), r['sku']))
        return {"products": matches[:filters.limit], "total_matches": len(matches),
                "returned": min(filters.limit, len(matches)), "truncated": len(matches) > filters.limit,
                "source_rows": len(rows), "source": source, "stock_kind": "CSV snapshot"}

    def check_stock(self, sku):
        rows, source = self._catalog()
        row = next((r for r in rows if r['sku'] == sku), None)
        if row is None:
            raise ToolError("not_found", "No product exists with this exact SKU.")
        return {"sku": sku, "quantity": int(row['stock']), "name": row['name'], "specs": row['specs'],
                "source": source, "stock_kind": "CSV snapshot; no inventory reservation or history"}

    def calculate(self, expression):
        return calculate(expression)

    def search_policies(self, query):
        if self.retriever is None:
            from advanced_rag.retrieval import retrieve_advanced
            retrieve = retrieve_advanced
        else:
            retrieve = self.retriever
        result = retrieve(query, db_dir=self.db_dir, history=None, rewrite=False, policies_only=True)
        self.policy_chunks.extend(result.chunks)
        return {"passages": [{"id": c.chunk_id, "source": c.source_file, "text": c.text} for c in result.chunks],
                "trace": result.trace, "provider_calls": 0}

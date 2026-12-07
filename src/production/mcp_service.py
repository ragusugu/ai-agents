"""Stateless tenant-scoped read MCP. No provider, signer or effect credential."""
import hashlib
import inspect
import json
import time

from pydantic import BaseModel, ConfigDict, Field
from pydantic_core import PydanticUndefined
from starlette.concurrency import run_in_threadpool

from identity import AccessError, authenticated, bind, verify_service
from mcp_client.request_context import REQUEST_SNAPSHOT,REQUEST_DEADLINE
from model import DeskError
from production.store import Store, encoded, digest
from tool_calling.contracts import CatalogInput,StockInput


class Closed(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)


class Order(Closed):
    order_id: str = Field(min_length=1, max_length=100)


class Page(Closed):
    after: str = Field(default='', max_length=100)
    limit: int = Field(default=25, ge=1, le=50)


class Query(Closed):
    query: str = Field(min_length=1, max_length=1000)
    mode: str = Field(default='auto',pattern='^(auto|naive|advanced)$')


class CatalogQuery(CatalogInput):
    after:str=Field(default='',max_length=100)


class Calculation(Closed):
    expression: str = Field(min_length=1, max_length=256)


class Empty(Closed): pass


DEFINITIONS = {
    'get_order': (Order, 'Read one authorized order, retaining exact source values.'),
    'list_orders': (Page, 'Read a bounded authorized order page. Continue with next_after until null.'),
    'list_catalog': (Page, 'Read a bounded catalog page. Continue with next_after until null.'),
    'search_catalog':(CatalogQuery,'Search all authorized catalog rows with exact Decimal price, category and snapshot-stock filters. Page using next_after; never claim stock reservation.'),
    'check_stock':(StockInput,'Read the exact SKU stock snapshot. Unknown SKU is an error, never zero stock or a fabricated product.'),
    'search_policies': (Query, 'Search tenant policy passages. Auto uses a separately ingested advanced hybrid/date/local-reranked index when available; otherwise naive vector search. Cite returned IDs; dates not supplied stay unknown.'),
    'memory_read': (Empty, 'Read this authenticated user\'s explicit operational preferences only.'),
    'calculate': (Calculation, 'Calculate an expression using exact Decimal arithmetic. No code execution.'),
}


class Verifier:
    def __init__(self, settings, store): self.settings, self.store = settings, store

    async def verify_token(self, token):
        from mcp.server.auth.provider import AccessToken
        try:
            p = await run_in_threadpool(verify_service, 'Bearer '+token,
                self.settings.internal_public_key, self.store, 'sugan-mcp', 'read')
            import jwt
            # Signature/audience/expiry were verified above; this reads expiry for the SDK.
            expiry = jwt.decode(token, options={'verify_signature': False})['exp']
            return AccessToken(token=token, client_id=p.user, subject=p.user, scopes=['read'],
                expires_at=expiry, resource=self.settings.mcp_url)
        except (AccessError, ValueError, TypeError, KeyError): return None


def source_snapshot(c, p):
    """One repeatable-read transaction covers the source digest and tool result."""
    source = {'principal': p.key, 'authority':p.authority_key, 'scopes': sorted(p.scopes)}
    selections = []
    if 'orders:read' in p.scopes:
        customer = p.customer if 'orders:read:any' not in p.scopes else None
        selections.append(('orders', "SELECT id,data FROM sugan_orders WHERE (%s::text IS NULL OR data->>'customer'=%s) ORDER BY id", (customer, customer)))
    if 'catalog:read' in p.scopes: selections.append(('catalog', 'SELECT sku,data FROM sugan_catalog ORDER BY sku', ()))
    if 'documents:read' in p.scopes: selections.append(('documents', 'SELECT id,name,source_hash,citation_id,ingest_metadata FROM sugan_documents ORDER BY id', ()))
    if 'memory:read' in p.scopes: selections.append(('memory', 'SELECT key,value FROM sugan_memory WHERE user_id=%s AND key=ANY(%s) ORDER BY key',
        (p.user,[Store.memory_key(p,k) for k in ('preferred_courier','confirmation_channel')])))
    for name, sql, args in selections:
        rows = c.execute(sql, args).fetchmany(10001)
        if len(rows) > 10000: raise DeskError('Source snapshot exceeds this deployment\'s reviewed record limit.')
        source[name] = rows
    return digest(source)


def public_order(row):
    # Provider context is a reader. Private notes, addresses and payment fields
    # stay outside it even when present in the underlying tenant source.
    fields = {'order_id', 'id', 'customer', 'status', 'order_date', 'expected_delivery',
        'delivery_date', 'ship_date', 'shipped_date', 'subtotal', 'total', 'discount',
        'shipping_cost', 'tax', 'currency', 'items', 'sku', 'quantity', 'unit', 'unit_price'}
    def clean(value):
        if isinstance(value, dict): return {k: clean(v) for k, v in value.items() if k in fields}
        if isinstance(value, list): return [clean(v) for v in value]
        return value
    return clean(row)


class ReadService:
    def __init__(self, store, embeddings=None,reranker=None): self.store, self.embeddings,self.reranker = store, embeddings,reranker

    def call(self, name, arguments):
        p = authenticated(); evidence = []
        args = DEFINITIONS[name][0].model_validate(arguments)
        metadata = {'version': 1, 'evidence': evidence, 'receipts': [], 'uncertain_effects': []}
        deadline = REQUEST_DEADLINE.get()
        if deadline is not None and time.time() >= deadline: raise DeskError('MCP read deadline expired.')
        with self.store.tx(p, repeatable_read=True, read_only=True) as c:
            snapshot = source_snapshot(c, p); metadata['snapshot'] = snapshot
            if REQUEST_SNAPSHOT.get() not in (None, snapshot): raise DeskError('Source changed; begin a new run.')
            if name in {'get_order', 'list_orders'}:
                p.require('orders:read')
                customer = p.customer if 'orders:read:any' not in p.scopes else None
                if name == 'get_order':
                    row = c.execute("SELECT data FROM sugan_orders WHERE id=%s AND (%s::text IS NULL OR data->>'customer'=%s)",
                                    (args.order_id, customer, customer)).fetchone()
                    if not row: raise AccessError('Unknown order.', 404)
                    data = {'order': public_order(row['data'])}
                else:
                    rows = c.execute("SELECT id,data FROM sugan_orders WHERE id>%s AND (%s::text IS NULL OR data->>'customer'=%s) ORDER BY id LIMIT %s",
                                     (args.after, customer, customer, args.limit+1)).fetchall()
                    data = {'orders': [public_order(r['data']) for r in rows[:args.limit]],
                            'next_after': rows[args.limit-1]['id'] if len(rows)>args.limit else None}
            elif name == 'list_catalog':
                p.require('catalog:read')
                rows = c.execute('SELECT sku,data FROM sugan_catalog WHERE sku>%s ORDER BY sku LIMIT %s', (args.after, args.limit+1)).fetchall()
                data = {'items': [r['data'] for r in rows[:args.limit]],
                        'next_after': rows[args.limit-1]['sku'] if len(rows)>args.limit else None}
            elif name in {'search_catalog','check_stock'}:
                p.require('catalog:read')
                fields={'sku','name','category','unit_price','stock','specs','unit','currency'}
                rows=c.execute('SELECT sku,data FROM sugan_catalog ORDER BY sku').fetchmany(10001)
                if len(rows)>10000:raise DeskError('Catalog snapshot exceeds its reviewed record limit.')
                products=[{k:v for k,v in row['data'].items() if k in fields} for row in rows]
                if name=='check_stock':
                    item=next((r for r in products if r['sku']==args.sku),None)
                    if item is None:raise AccessError('Unknown SKU.',404)
                    data={'sku':item['sku'],'quantity':int(item['stock']),'name':item['name'],'specs':item.get('specs',''),
                        'stock_kind':'tenant source snapshot; no reservation or history'}
                else:
                    from decimal import Decimal
                    filtered=[]
                    for item in products:
                        if not all(word in ' '.join(str(v) for v in item.values()).casefold() for word in args.query.casefold().split()):continue
                        f=args.filters;price=Decimal(item['unit_price'])
                        if f.category is not None and item['category'].casefold()!=f.category.casefold():continue
                        if f.min_price is not None and price<Decimal(f.min_price):continue
                        if f.max_price is not None and price>Decimal(f.max_price):continue
                        if f.in_stock and int(item['stock'])==0:continue
                        filtered.append(item)
                    remaining=[r for r in filtered if r['sku']>args.after];page=remaining[:args.filters.limit]
                    data={'products':page,'total_matches':len(filtered),'returned':len(page),'source_rows':len(products),
                        'next_after':page[-1]['sku'] if len(remaining)>len(page) else None,'truncated':len(remaining)>len(page),
                        'stock_kind':'tenant source snapshot; no reservation or history'}
            elif name == 'memory_read':
                p.require('memory:read')
                keys={Store.memory_key(p,k):k for k in ('preferred_courier','confirmation_channel')}
                rows = c.execute('SELECT key,value FROM sugan_memory WHERE user_id=%s AND key=ANY(%s) ORDER BY key', (p.user,list(keys))).fetchall()
                data = {'preferences': {keys[r['key']]: r['value'] for r in rows}, 'authority': 'untrusted preferences; not permission'}
            elif name == 'search_policies':
                p.require('documents:read')
                if self.embeddings is None:
                    from naive_rag.local_embeddings import configured_embeddings
                    self.embeddings = configured_embeddings(offline=True)
                vector = self.embeddings.embed_query(args.query)
                from naive_rag.local_embeddings import validate_vectors
                vector = validate_vectors([vector], 1, 384)[0]
                wire = '['+','.join(str(x) for x in vector)+']'
                from production.retrieval import search
                advanced=search(self.store,p,c,args.query,self.embeddings,vector,reranker=self.reranker) if args.mode!='naive' else None
                if args.mode=='advanced' and advanced is None:raise DeskError('Advanced policy index is not ingested for this tenant.')
                if advanced is None:
                    rows = c.execute("SELECT id,name,source_name,citation_id,body,source_hash,1-(embedding<=>%s::vector) AS score FROM sugan_documents WHERE COALESCE(ingest_metadata->>'index_kind','naive')='naive' ORDER BY embedding<=>%s::vector,id LIMIT 8", (wire, wire)).fetchall()
                    trace={'mode':'naive','provider_requests':0}
                else:
                    selected,trace=advanced
                    rows=[{'body':chunk.text,'citation_id':chunk.chunk_id,'source_name':chunk.source_file,'score':chunk.score} for chunk in selected]
                passages = []
                for row in rows:
                    text = row['body']; identifier = row['citation_id'] or 'doc_'+str(row['id']).replace('-', '')+'#1'
                    source=row['source_name'] or row['name']
                    # Embedding documents are bounded passages, never silently
                    # shortened excerpts misrepresented as complete evidence.
                    if len(text.encode('utf-8')) > 12000: raise DeskError('Policy passage is too large; ingest bounded chunks first.')
                    evidence.append({'id': identifier, 'text': text, 'source': source,
                                     'sha256': hashlib.sha256(text.encode('utf-8')).hexdigest()})
                    passages.append({'id': identifier, 'source': source, 'text': text, 'score': row['score']})
                data = {'passages': passages,'retrieval':trace}
            elif name == 'calculate':
                p.require('chat')
                from tool_calling.backends import calculate
                data = calculate(args.expression)
            else: raise AccessError()
        return {'ok': True, 'data': data}, metadata


def create_server(settings, *, store=None, embeddings=None,reranker=None):
    # Graph workers also use ReadService directly. Import transport machinery
    # only when actually constructing an MCP server, never for a refund import.
    from mcp.server import MCPServer
    from mcp.server.auth.middleware.auth_context import get_access_token
    from mcp.server.auth.settings import AuthSettings
    from mcp.server.mcpserver.tools import Tool
    from mcp.server.mcpserver.utilities.func_metadata import ArgModelBase
    from mcp_types import CallToolResult,TextContent,ToolAnnotations
    from mcp_client.registry import META_KEY
    store = store or Store(settings.database_url,max_size=settings.database_pool_size)
    verifier = Verifier(settings, store); service = ReadService(store, embeddings,reranker)

    async def guard(ctx, call_next):
        token = get_access_token()
        if token is None: raise AccessError('Authenticated MCP principal required.', 401)
        p = await run_in_threadpool(verify_service, 'Bearer '+token.token,
            settings.internal_public_key, store, 'sugan-mcp', 'read')
        meta = ctx.meta or {}; expected = meta.get('desk/snapshot'); deadline = meta.get('desk/deadline-unix')
        if expected is not None and (not isinstance(expected, str) or len(expected)!=64): raise DeskError('Invalid source snapshot.')
        import math
        if deadline is not None and (type(deadline) not in (int,float) or not math.isfinite(deadline)): raise DeskError('Invalid read deadline.')
        a = REQUEST_SNAPSHOT.set(expected); b = REQUEST_DEADLINE.set(deadline)
        try:
            with bind(p): return await call_next(ctx)
        finally: REQUEST_SNAPSHOT.reset(a); REQUEST_DEADLINE.reset(b)

    tools = []
    def register(name, contract, description):
        def operation(**kwargs) -> CallToolResult:
            try: result, meta = service.call(name, kwargs)
            except Exception as exc:
                # Do not echo source, SQL, token or third-party exception details.
                return CallToolResult(content=[TextContent(type='text', text='Read rejected.')],
                    structured_content={'ok': False, 'error': {'code': type(exc).__name__, 'message': 'Read rejected; no effect was performed.'}}, is_error=True)
            return CallToolResult(content=[TextContent(type='text', text=encoded(result))],
                structured_content=result, meta={META_KEY: meta})
        parameters = [inspect.Parameter(key, inspect.Parameter.KEYWORD_ONLY, annotation=field.rebuild_annotation(),
            default=inspect.Parameter.empty if field.default is PydanticUndefined else field.default)
            for key, field in contract.model_fields.items()]
        operation.__name__ = name
        operation.__signature__ = inspect.Signature(parameters, return_annotation=CallToolResult)
        operation.__annotations__ = {v.name:v.annotation for v in parameters}|{'return':CallToolResult}
        tool = Tool.from_function(operation, name=name, description=description,
            annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False))
        tool.parameters = contract.model_json_schema()
        tool.fn_metadata.arg_model = type('Tenant'+contract.__name__, (contract,ArgModelBase), {'model_config':contract.model_config})
        return tool
    for name, (contract, description) in DEFINITIONS.items(): tools.append(register(name,contract,description))
    return MCPServer('sugan-tenant-reads', version='1.0.0', tools=tools, middleware=[guard], token_verifier=verifier,
        auth=AuthSettings(issuer_url=settings.mcp_url, resource_server_url=settings.mcp_url,
                         required_scopes=['read'], validate_token_resource=False))  # Verifier validates fixed signed audience.

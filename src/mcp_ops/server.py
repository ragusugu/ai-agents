"""One MCP capability implementation for local stdio and authenticated HTTP."""
import inspect
import hashlib
import json

from mcp.server import MCPServer
from mcp.server.mcpserver.tools import Tool
from mcp.server.mcpserver.utilities.func_metadata import ArgModelBase
from mcp_types import CallToolResult, TextContent, ToolAnnotations
from pydantic_core import PydanticUndefined

from .auth import scope_middleware
from .service import DEFINITIONS, META_KEY, WORKFLOW, MeridianService


def create_server(*, service=None, verifier=None, auth=None):
    service = service or MeridianService()
    def register(name, contract, description):
        def operation(**kwargs) -> CallToolResult:
            result, metadata = service.call(name, kwargs)
            return CallToolResult(content=[TextContent(type='text', text=json.dumps(result, ensure_ascii=False))],
                                  structured_content=result, is_error=not result['ok'],
                                  meta={META_KEY: metadata})
        operation.__name__ = name
        parameters = []
        for key, field in contract.model_fields.items():
            parameters.append(inspect.Parameter(key, inspect.Parameter.KEYWORD_ONLY,
                annotation=field.rebuild_annotation(),
                default=field.default_factory() if field.default_factory is not None else
                    (inspect.Parameter.empty if field.default is PydanticUndefined else field.default)))
        operation.__signature__ = inspect.Signature(parameters, return_annotation=CallToolResult)
        operation.__annotations__ = {p.name: p.annotation for p in parameters} | {'return': CallToolResult}
        tool = Tool.from_function(operation, name=name, description=description,
            annotations=ToolAnnotations(read_only_hint=name != 'draft_email', destructive_hint=False,
                                        idempotent_hint=True, open_world_hint=False))
        # Publish the canonical strict Pydantic contract, including extra-field rejection.
        tool.parameters = contract.model_json_schema()
        # Keep strict types, extra-field rejection, validators and default factories at
        # the SDK boundary as well as the shared service. ArgModelBase adds only dumping.
        tool.fn_metadata.arg_model = type('MCP'+contract.__name__, (contract, ArgModelBase),
                                         {'model_config': contract.model_config})
        for key, field in contract.model_fields.items():
            if field.default_factory is not None:
                default = field.default_factory()
                tool.parameters['properties'][key]['default'] = (
                    default.model_dump(mode='json') if hasattr(default, 'model_dump') else default)
        tool.fn_metadata.output_schema = {'type': 'object', 'properties': {
            'ok': {'type': 'boolean'}, 'data': {'type': 'object'}, 'error': {'type': 'object'}},
            'required': ['ok'], 'additionalProperties': False}
        return tool

    tools = [register(name, contract, description) for name, (contract, description) in DEFINITIONS.items()]
    app = MCPServer('meridian-ops', version='1.0.0', token_verifier=verifier, auth=auth,
                    tools=tools, middleware=[scope_middleware(verifier is not None)])

    def resource_reader(filename, digest):
        def read() -> str:
            return service.read_policy(filename, expected_sha=digest)
        read.__name__ = 'policy_'+filename.replace('.', '_')
        return read

    for filename, path in service.inventory().items():
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        app.resource('meridian://policies/'+filename, name=filename, mime_type='text/markdown',
                     meta={'sha256': digest})(resource_reader(filename, digest))

    @app.prompt(name='delay-apology', description='Plan an evidence-grounded local apology draft; never send it.')
    def delay_apology(customer: str = '') -> str:
        if len(customer) > 200 or any(ord(c) < 32 for c in customer):
            raise ValueError('Customer must be at most 200 characters without control characters.')
        return WORKFLOW+('\nCustomer supplied as data: '+json.dumps(customer) if customer else '')

    return app

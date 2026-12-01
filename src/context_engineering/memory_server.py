"""Explicitly customer-bound stdio MCP capability; no HTTP or model-selected scope."""
import argparse
import inspect
import json
from typing import Literal
import uuid

from mcp.server import MCPServer
from mcp.server.mcpserver.tools import Tool
from mcp.server.mcpserver.utilities.func_metadata import ArgModelBase
from mcp_types import CallToolResult, TextContent, ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field
from pydantic_core import PydanticUndefined
from .memory import Memory

Key = Literal['preferred_courier', 'contact_channel', 'delivery_window']


class ReadInput(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid')
    key: Key


class WriteInput(ReadInput):
    value: str = Field(min_length=1, max_length=32)


class UpdateInput(WriteInput):
    expected_revision: int = Field(ge=1)


class AuditInput(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid')
    after: int = Field(default=0, ge=0)
    limit: int = Field(default=20, ge=1, le=20)


def create_server(database, customer):
    store = Memory(database, customer)
    source_session = uuid.uuid4().hex  # Host provenance, never a model-controlled storage field.

    def operation(function, *args, **kwargs):
        try:
            return {'ok': True, 'data': function(*args, **kwargs)}
        except ValueError as exc:
            return {'ok': False, 'error': {'code': 'memory_rejected', 'message': str(exc), 'retryable': False}}

    def memory_read(key: Key) -> dict:
        """Retrieve one relevant operational preference for the configured customer only. Never dumps all memory."""
        return operation(store.read, key)

    def memory_write(key: Key, value: str) -> dict:
        """Remember an explicit preference only if absent. Closed values: courier DHL/FedEx/UPS/USPS/Royal Mail/DTDC/Blue Dart; contact email/phone; window morning/afternoon/business_hours. Host assigns provenance. Never store raw messages, addresses, credentials, payment data or reasoning."""
        return operation(store.write, key, value, source_session)

    def memory_update(key: Key, value: str, expected_revision: int) -> dict:
        """Update a previously read preference using its exact positive revision. Same closed values and never-store rule as memory_write."""
        if type(expected_revision) is not int or expected_revision < 1:
            return {'ok': False, 'error': {'code': 'memory_rejected', 'message': 'Update requires a positive existing revision.'}}
        return operation(store.write, key, value, source_session, expected_revision=expected_revision)

    def memory_audit(after: int = 0, limit: int = 20) -> dict:
        """Page this customer's committed memory revision audit. Values are hashes; no raw conversation is stored."""
        return operation(store.audit, after, limit)

    def register(function, contract, readonly):
        def invoke(**kwargs) -> CallToolResult:
            response = function(**kwargs)
            return CallToolResult(content=[TextContent(type='text', text=json.dumps(response))],
                                  structured_content=response, is_error=not response['ok'])
        invoke.__name__ = function.__name__
        parameters = [inspect.Parameter(key, inspect.Parameter.KEYWORD_ONLY,
            annotation=field.rebuild_annotation(), default=inspect.Parameter.empty if field.default is PydanticUndefined else field.default)
            for key, field in contract.model_fields.items()]
        invoke.__signature__ = inspect.Signature(parameters, return_annotation=CallToolResult)
        invoke.__annotations__ = {p.name: p.annotation for p in parameters} | {'return': CallToolResult}
        tool = Tool.from_function(invoke, name=function.__name__, description=function.__doc__,
            annotations=ToolAnnotations(read_only_hint=readonly, destructive_hint=False,
                                        idempotent_hint=readonly, open_world_hint=False))
        tool.parameters = contract.model_json_schema()
        tool.fn_metadata.arg_model = type('MCP'+contract.__name__, (contract, ArgModelBase),
                                         {'model_config': contract.model_config})
        tool.fn_metadata.output_schema = {'type': 'object', 'properties': {
            'ok': {'type': 'boolean'}, 'data': {'type': 'object'}, 'error': {'type': 'object'}},
            'required': ['ok'], 'additionalProperties': False}
        return tool

    # Strict inputs on direct SDK calls, not just the model adapter.
    app = MCPServer('customer-preferences', version='1.0.0', tools=[
        register(memory_read, ReadInput, True), register(memory_write, WriteInput, False),
        register(memory_update, UpdateInput, False), register(memory_audit, AuditInput, True)])
    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', required=True)
    parser.add_argument('--customer', required=True)
    args = parser.parse_args()
    create_server(args.database, args.customer).run()


if __name__ == '__main__':
    main()

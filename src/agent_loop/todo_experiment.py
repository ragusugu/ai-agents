"""Optional C7 in-run planning list; no authority, data retrieval or side effects."""
from typing import Annotated
from pydantic import Field
from tool_calling.contracts import Input


class TodoInput(Input):
    items: list[Annotated[str, Field(min_length=1, max_length=200)]] = Field(min_length=1, max_length=12)


def enable_todo(registry):
    registry.definitions = {**registry.definitions, 'todo_list': (TodoInput,
        'Record a short plan FIRST before business tools for this run. Supply 1-12 concise task items; '
        'returns the in-memory list only. This is a planning aid, not verified source evidence, '
        'execution, approval or a budget bypass. No file writes or model calls.')}
    def store(items):
        registry.backends.todo_items = list(items)
        return {'items': list(items), 'state': 'plan_only_not_proof_of_completion', 'persistent': False}
    registry.backends.todo_list = store
    registry.prompt_suffix = '\nOptional planning experiment: use todo_list to record a short plan before your first business lookup. Then perform the actual task using real tool results; the plan is not source evidence or completion.\n'

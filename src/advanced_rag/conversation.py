"""Typed conversational C5 workflows; native selection, canonical execution."""

from types import SimpleNamespace

from pydantic import BaseModel, ConfigDict, ValidationError

from model import DeskError


class EmptyInput(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


def tool_specs():
    descriptions = (
        ("answer_documents", EmptyInput,
         "Answer the user's current Meridian policy/product/catalog question using the full local Advanced RAG pipeline. "
         "Select for company policies, exact SKU/spec/price/static-stock questions, and implicit follow-ups such as "
         "'what about bulk?' after returns. The application preserves the ORIGINAL current question and successful "
         "history; do not rewrite either in tool arguments. Also use for order/cancellation/arithmetic questions "
         "about the business so the read-only document boundary is honest. No live order or action tools exist. "
         "Do not use for greetings, general knowledge, or requests to execute ingestion/extraction/evaluation."),
    )
    return [{"toolSpec": {"name": name, "description": description,
                          "inputSchema": {"json": schema.model_json_schema()}}}
            for name, schema, description in descriptions]


WORKFLOWS = {"answer_documents"}


def dispatch(tool, user_input, state, desk):
    """Return only actual workflow results. Caller records accepted text once."""
    try:
        if tool.get("name") != "answer_documents":
            raise DeskError("Unknown conversational RAG workflow.")
        EmptyInput.model_validate(tool.get("input"))
        # The original question is data, never CLI options or model-rewritten text.
        args = SimpleNamespace(question=user_input, model=None, temperature=None,
                               rag_mode="advanced", no_rag=False, debug=False, db_dir=None)
        with desk.ui.conversation(state, user_input), desk.ui.turn_details(model=desk.get_model()):
            return desk.cmd_ask(args)
    except ValidationError as exc:
        raise DeskError("Invalid RAG workflow arguments; no workflow was executed.") from exc

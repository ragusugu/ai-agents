"""Strict published inputs for the five read-only Challenge 6 tools."""

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Input(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)


class OrderInput(Input):
    order_id: str = Field(pattern=r"^MS-\d{5}$", description="Exact order ID supplied by the user, e.g. MS-10422; never invent an ID.")


class StockInput(Input):
    sku: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9]+(?:-[A-Za-z0-9]+)+$", description="Exact catalog SKU, e.g. MS-VLV-0200.")


class Filters(Input):
    category: str | None = Field(default=None, min_length=1, max_length=100)
    min_price: str | None = Field(default=None, pattern=r"^\d{1,12}(?:\.\d{1,2})?$", description="Minimum unit price as a decimal string in catalog currency; no currency conversion.")
    max_price: str | None = Field(default=None, pattern=r"^\d{1,12}(?:\.\d{1,2})?$", description="Maximum unit price as a decimal string in catalog currency.")
    in_stock: bool = False
    limit: int = Field(default=10, ge=1, le=20, description="Maximum returned products; total_matches reports all matches.")

    @model_validator(mode="after")
    def range_check(self):
        from decimal import Decimal
        if self.min_price is not None and self.max_price is not None and Decimal(self.min_price) > Decimal(self.max_price):
            raise ValueError("min_price exceeds max_price")
        return self


class CatalogInput(Input):
    query: str = Field(min_length=1, max_length=300, description="Exact SKU or product words. All words must match a product; no invented products.")
    filters: Filters = Field(default_factory=Filters)


class CalculateInput(Input):
    expression: str = Field(min_length=1, max_length=512, description="Decimal literals, + - * /, parentheses and unary signs only. Write 12 percent as 12 / 100. No currency symbols, names, functions or powers.")


class PolicyInput(Input):
    query: str = Field(min_length=1, max_length=1000, description="Standalone policy question preserving identifiers, dates and current/historical/comparison intent.")


DEFINITIONS = {
    "get_order": (OrderInput, "Look up one exact order and its line items in the current local SQLite database. Use for status, recorded dates, carrier or stored totals. Unknown IDs return not_found. No tracking feed, promised delivery, customer-wide listing, cancellation or mutation."),
    "search_catalog": (CatalogInput, "Search every product in the current CSV by exact SKU or all product words, with optional category, min_price, max_price, in_stock and limit filters. Prices remain decimal strings in source currency; stock is a snapshot. Results are deterministic and include total_matches/truncated; no reservation or currency conversion."),
    "check_stock": (StockInput, "Read available quantity and selling-unit context for one exact SKU from the current CSV snapshot. Use for quantity availability, not historical restocking or live warehouse status. Unknown SKU returns not_found; no reservation."),
    "calculate": (CalculateInput, "Compute numeric arithmetic reliably with a bounded safe Decimal evaluator. Use for totals and discounts, e.g. 340 * 1875 * (1 - 12 / 100). Returns an unrounded 38-significant-digit-context result and a separately labelled half-up two-decimal amount. No currency inference/conversion, intermediate money rounding, code, functions or powers."),
    "search_policies": (PolicyInput, "Search the Challenge 5 policy-only index using local hybrid retrieval and reranking. Supply a standalone question with required order dates; returns up to five real cited passages, versions and provenance. Use exact returned [file.md#N] citations. No generated policy answer or hidden model call. No evidence is an empty result, not permission to invent policy."),
}


def tool_config():
    return {"tools": [{"toolSpec": {"name": name, "description": description,
            "inputSchema": {"json": contract.model_json_schema()}}}
            for name, (contract, description) in DEFINITIONS.items()]}

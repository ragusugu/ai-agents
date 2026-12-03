"""Closed compact specialist reports and bounded lead plans."""
from pydantic import BaseModel,ConfigDict,Field


class Closed(BaseModel):
    model_config=ConfigDict(strict=True,extra='forbid')


class Slice(Closed):
    start:int=Field(ge=0)
    count:int=Field(ge=1,le=50)


class Plan(Closed):
    batches:list[Slice]=Field(min_length=1,max_length=100)


class PricingFinding(Closed):
    order_id:str
    line_id:str
    sku:str
    charged_price:str
    catalog_price:str


class PricingReport(Closed):
    pricing:list[PricingFinding]=Field(max_length=20)
    limitations:list[str]=Field(max_length=6)


class PolicyFinding(Closed):
    order_id:str
    policy_source:str
    reason:str=Field(min_length=1,max_length=300)


class PolicyReport(Closed):
    policy:list[PolicyFinding]=Field(max_length=10)
    limitations:list[str]=Field(max_length=6)


class Combined(Closed):
    pricing:list[PricingFinding]=Field(max_length=20)
    policy:list[PolicyFinding]=Field(max_length=10)
    limitations:list[str]=Field(max_length=6)


class Summary(Closed):
    summary:str=Field(min_length=1,max_length=3000)
    limitations:list[str]=Field(max_length=6)

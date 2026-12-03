"""Closed workflow contracts; money never passes through binary floats."""
from decimal import Decimal
import re
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from model import DeskError

VERSION = 'c11-refund-v1'


def money(value):
    if type(value) not in (str, int) or not re.fullmatch(r'\d{1,12}(?:\.\d{1,2})?', str(value)):
        raise DeskError('Money must be a positive decimal string with at most two places.')
    result = Decimal(value)
    if result <= 0:
        raise DeskError('Money must be positive.')
    return format(result, '.2f')


class Contract(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid')


class Classification(Contract):
    intent: Literal['refund', 'other']


class PolicyResult(Contract):
    eligible: bool = Field(description='Intrinsic refund-policy eligibility, independent of approval status or auto threshold. True when allowed subject to human approval. False only when policy prohibits the refund itself; lack of automatic approval is not ineligibility.')
    human_required: bool = Field(description='True when a human decision is required. This does not mean eligible=false and is never an approval grant.')
    citations: list[str] = Field(min_length=1, max_length=12)
    reason: str = Field(min_length=1, max_length=1000)


class FraudResult(Contract):
    risk: Literal['clear', 'review', 'reject']
    reason: str = Field(min_length=1, max_length=1000)


class Draft(Contract):
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=6000)


class Critique(Contract):
    passed: bool
    feedback: str = Field(max_length=1000)

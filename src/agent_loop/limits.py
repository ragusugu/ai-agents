"""Explicit run limits. Token accounting is a reported-usage checkpoint, not a tokenizer."""
from dataclasses import dataclass
from decimal import Decimal
import math

from model import DeskError


@dataclass(frozen=True)
class Limits:
    max_steps: int
    seconds: float
    token_budget: int
    output_tokens: int = 1024
    repeat_limit: int = 2
    cost_budget: Decimal | None = None
    prices: dict | None = None

    def __post_init__(self):
        for name, minimum, maximum in [('max_steps', 0, 100), ('token_budget', 0, 10_000_000),
                                       ('output_tokens', 1, 4096), ('repeat_limit', 1, 10)]:
            value = getattr(self, name)
            if type(value) is not int or not minimum <= value <= maximum:
                raise DeskError(f'Invalid agent {name}: expected integer {minimum}..{maximum}.')
        if type(self.seconds) not in (int, float) or not math.isfinite(self.seconds) or not 0 < self.seconds <= 3600:
            raise DeskError('Agent seconds must be finite and between 0 and 3600.')
        if self.cost_budget is not None:
            keys = {'inputTokens', 'outputTokens', 'cacheReadInputTokens', 'cacheWriteInputTokens'}
            if not isinstance(self.cost_budget, Decimal) or not self.cost_budget.is_finite() or self.cost_budget <= 0:
                raise DeskError('Agent cost budget must be a positive finite Decimal.')
            if not self.prices or set(self.prices) != keys or any(
                not isinstance(v, Decimal) or not v.is_finite() or v < 0 for v in self.prices.values()
            ):
                raise DeskError('Cost checkpoints require explicit model-bound input/output/cache USD-per-million prices.')


def usage_charge(usage):
    """Bedrock cache input counts are separate; reasoning is included in output.

    Retain totalTokens/reasoning in raw trace; never add them a second time.
    """
    keys = ('inputTokens', 'outputTokens', 'cacheReadInputTokens', 'cacheWriteInputTokens')
    if not isinstance(usage, dict) or not {'inputTokens', 'outputTokens'} <= usage.keys():
        raise DeskError('Missing agent token usage; no further work is allowed.')
    if any(type(usage.get(k, 0)) is not int or usage.get(k, 0) < 0 for k in keys):
        raise DeskError('Invalid agent usage counters.')
    return sum(usage.get(k, 0) for k in keys)


def price_charge(usage, prices):
    return sum((Decimal(usage.get(k, 0))*v for k, v in prices.items()), Decimal(0))/Decimal(1_000_000)

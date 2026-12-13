"""Cost meter. Every model call and every search is recorded here; the meter stops a question at the cap."""
from dataclasses import dataclass, field

from . import mhp_llm

REPORTED_FALLBACK = (10.0, 50.0)   # conservative guess for pre-call estimates when a provider reports cost after the call


class BudgetExceeded(Exception):
    pass


@dataclass
class CostMeter:
    cap_usd: float
    spent_usd: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    cache_read: int = 0
    cache_write: int = 0
    searches: int = 0
    search_usd: float = 0.0
    calls: list = field(default_factory=list)

    def would_exceed(self, estimate_usd: float) -> bool:
        return self.spent_usd + estimate_usd > self.cap_usd

    def check(self, estimate_usd: float = 0.0, step: str = "") -> None:
        if self.would_exceed(estimate_usd):
            raise BudgetExceeded(
                f"stopped before '{step}': ${self.spent_usd:.3f} spent, next step ~${estimate_usd:.3f}, cap ${self.cap_usd:.2f}"
            )

    def record_model(self, step: str, usage: "mhp_llm.Usage") -> None:
        self.spent_usd += usage.cost_usd
        self.tokens_in += usage.input_tokens + usage.cache_read_tokens + usage.cache_write_tokens
        self.tokens_out += usage.output_tokens
        self.cache_read += usage.cache_read_tokens
        self.cache_write += usage.cache_write_tokens
        self.calls.append({"step": step, **usage.as_dict()})

    def record_search(self, provider: str, cost_usd: float) -> None:
        self.spent_usd += cost_usd
        self.search_usd += cost_usd
        self.searches += 1


def estimate(ref: str, tokens_in: int, tokens_out: int) -> float:
    try:
        info = mhp_llm.model_info(ref)
        p_in = info.input_per_mtok if info.input_per_mtok is not None else REPORTED_FALLBACK[0]
        p_out = info.output_per_mtok if info.output_per_mtok is not None else REPORTED_FALLBACK[1]
    except mhp_llm.LLMError:
        p_in, p_out = REPORTED_FALLBACK
    return (tokens_in * p_in + tokens_out * p_out) / 1_000_000

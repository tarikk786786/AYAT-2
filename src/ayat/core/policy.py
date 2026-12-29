"""Permission and zero-cost policy checks executed before any action."""

from __future__ import annotations

from dataclasses import dataclass

from ayat.core.contracts import CommandRequest


@dataclass(frozen=True, slots=True)
class PolicyDecision:
    """Result of a pre-execution policy evaluation."""

    allowed: bool
    reason: str = ""


class PolicyEngine:
    """Enforces local-first, zero-mandatory-cost, and explicit-permission rules."""

    def check_command(self, request: CommandRequest, *, estimated_cost_inr: float = 0.0) -> PolicyDecision:
        """Validate whether a command may execute under current policy."""
        if not request.text or not request.text.strip():
            return PolicyDecision(allowed=False, reason="Command text cannot be empty.")
        if request.require_free and estimated_cost_inr > 0.0:
            return PolicyDecision(allowed=False, reason="Paid escalation denied under zero-cost policy.")
        return PolicyDecision(allowed=True)

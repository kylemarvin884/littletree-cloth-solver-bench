"""Solver policies: the plug-in point for custom or learned solvers.

A policy decides the *budget* of each frame's solve (tolerance, iteration cap,
whether to restart from a cold guess). The solvers themselves remain classic
iterative methods, so a policy cannot cheat by changing the linear system.

Three deterministic, non-learned baselines are provided:

``residual``
    Stop as soon as ``||r||/||b|| <= tol``; iterate at most ``max_iterations``.

``fixed``
    Ignore the tolerance and always perform ``iterations`` iterations.

``adaptive``
    Shrink the iteration budget towards the work the previous frame actually
    used; after a frame that failed to converge, reset the budget and force a
    cold restart on the next frame.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from .solvers import SolveOptions


class PolicyError(ValueError):
    """Raised for unknown policies or invalid policy settings."""


@dataclass(frozen=True)
class PolicyRequest:
    """Everything a policy needs to plan one frame."""

    frame: int
    frames: int
    tolerance: float
    max_iterations: int
    omega: float


@dataclass(frozen=True)
class PolicyFeedback:
    """Outcome of the frame a policy just planned."""

    frame: int
    iterations: int
    converged: bool
    rel_residual: float


class Policy(Protocol):
    name: str

    def plan(self, request: PolicyRequest) -> SolveOptions: ...

    def observe(self, feedback: PolicyFeedback) -> None: ...


class ResidualPolicy:
    """Residual-triggered early exit with the configured iteration cap."""

    name = "residual"

    def plan(self, request: PolicyRequest) -> SolveOptions:
        return SolveOptions(
            tolerance=request.tolerance,
            max_iterations=request.max_iterations,
            omega=request.omega,
        )

    def observe(self, feedback: PolicyFeedback) -> None:
        del feedback


class FixedIterationsPolicy:
    """Always run a fixed number of iterations (tolerance disabled)."""

    name = "fixed"

    def __init__(self, iterations: int) -> None:
        if iterations < 1:
            raise PolicyError(f"fixed iterations must be >= 1, got {iterations}")
        self._iterations = int(iterations)

    def plan(self, request: PolicyRequest) -> SolveOptions:
        # The run-level cap is authoritative: a fixed policy may request fewer
        # iterations, never more than ``--max-iter``.
        iterations = min(self._iterations, request.max_iterations)
        return SolveOptions(
            tolerance=0.0,
            max_iterations=iterations,
            omega=request.omega,
        )

    def observe(self, feedback: PolicyFeedback) -> None:
        del feedback


class AdaptiveRestartPolicy:
    """Budget adaptation with a cold restart after non-convergence."""

    name = "adaptive"
    _MIN_BUDGET = 8

    def __init__(self, *, max_iterations: int) -> None:
        if max_iterations < 1:
            raise PolicyError(f"max_iterations must be >= 1, got {max_iterations}")
        self._cap = int(max_iterations)
        self._budget = int(max_iterations)
        self._force_cold = False

    def plan(self, request: PolicyRequest) -> SolveOptions:
        # The run-level cap and the policy cap both bound the budget, including
        # the small-iteration floor, so the displayed --max-iter always holds.
        ceiling = min(self._cap, request.max_iterations)
        budget = min(ceiling, max(self._MIN_BUDGET, self._budget))
        options = SolveOptions(
            tolerance=request.tolerance,
            max_iterations=budget,
            omega=request.omega,
            force_cold_start=self._force_cold,
        )
        # A forced restart applies to a single frame only.
        self._force_cold = False
        return options

    def observe(self, feedback: PolicyFeedback) -> None:
        if feedback.converged:
            grown = round(1.5 * max(feedback.iterations, 1)) + 4
            self._budget = min(self._cap, max(self._MIN_BUDGET, grown))
        else:
            self._budget = self._cap
            self._force_cold = True


_POLICY_NAME_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
PolicyFactory = Callable[..., Policy]


def _residual_factory(**kwargs: object) -> Policy:
    del kwargs
    return ResidualPolicy()


def _fixed_factory(*, fixed_iterations: int = 100, **kwargs: object) -> Policy:
    del kwargs
    return FixedIterationsPolicy(fixed_iterations)


def _adaptive_factory(*, max_iterations: int, **kwargs: object) -> Policy:
    del kwargs
    return AdaptiveRestartPolicy(max_iterations=max_iterations)


_FACTORIES: dict[str, PolicyFactory] = {
    "residual": _residual_factory,
    "fixed": _fixed_factory,
    "adaptive": _adaptive_factory,
}


def policy_names() -> tuple[str, ...]:
    """Names of the available policies, including ones registered at runtime."""
    return tuple(sorted(_FACTORIES))


def register_policy(name: str, factory: PolicyFactory, *, replace: bool = False) -> str:
    """Register a policy factory.

    The factory is called as
    ``factory(max_iterations=<int>, fixed_iterations=<int>)`` and must return a
    fresh :class:`Policy` instance. Custom policies receive a
    :class:`PolicyRequest` per frame and return :class:`SolveOptions`.
    """
    if not isinstance(name, str) or not _POLICY_NAME_RE.match(name):
        raise PolicyError("policy names must match ^[a-z][a-z0-9_-]{0,31}$")
    if not callable(factory):
        raise PolicyError("policy factory must be callable")
    if name in _FACTORIES and not replace:
        raise PolicyError(f"policy {name!r} is already registered")
    _FACTORIES[name] = factory
    return name


def make_policy(name: str, *, max_iterations: int, fixed_iterations: int = 100) -> Policy:
    """Create a fresh policy instance (policies are stateful)."""
    try:
        factory = _FACTORIES[name]
    except KeyError:
        raise PolicyError(
            f"unknown policy {name!r}; available: {', '.join(policy_names())}"
        ) from None
    return factory(max_iterations=max_iterations, fixed_iterations=fixed_iterations)

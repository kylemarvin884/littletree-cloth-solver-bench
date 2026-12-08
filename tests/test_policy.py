"""Policy plug-in point tests."""

from __future__ import annotations

import pytest

from clothbench.policy import (
    AdaptiveRestartPolicy,
    FixedIterationsPolicy,
    PolicyError,
    PolicyFeedback,
    PolicyRequest,
    ResidualPolicy,
    make_policy,
    policy_names,
    register_policy,
)

REQUEST = PolicyRequest(
    frame=1, frames=10, tolerance=1e-6, max_iterations=100, omega=1.5
)


def test_residual_policy_uses_the_request_budget():
    options = ResidualPolicy().plan(REQUEST)
    assert options.tolerance == 1e-6
    assert options.max_iterations == 100
    assert options.omega == 1.5
    assert not options.force_cold_start


def test_fixed_policy_disables_the_tolerance():
    policy = FixedIterationsPolicy(7)
    options = policy.plan(REQUEST)
    assert options.tolerance == 0.0
    assert options.max_iterations == 7
    assert not options.force_cold_start
    with pytest.raises(PolicyError):
        FixedIterationsPolicy(0)


def test_fixed_policy_respects_the_run_cap():
    policy = FixedIterationsPolicy(7)
    capped = policy.plan(PolicyRequest(1, 1, 1e-6, 3, 1.5))
    assert capped.max_iterations == 3


def test_adaptive_policy_shrinks_and_resets():
    policy = AdaptiveRestartPolicy(max_iterations=100)
    first = policy.plan(REQUEST)
    assert first.max_iterations == 100
    assert not first.force_cold_start

    # 30 iterations used -> budget grows to round(45)+4 = 49
    policy.observe(PolicyFeedback(frame=1, iterations=30, converged=True, rel_residual=1e-7))
    second = policy.plan(REQUEST)
    assert second.max_iterations == 49

    # 1 iteration used -> budget would be 8 (floor), and it is already 8
    policy.observe(PolicyFeedback(frame=2, iterations=1, converged=True, rel_residual=1e-9))
    third = policy.plan(REQUEST)
    assert third.max_iterations == 8

    # a failed frame resets to the cap and forces exactly one cold restart
    policy.observe(PolicyFeedback(frame=3, iterations=8, converged=False, rel_residual=1e-2))
    fourth = policy.plan(REQUEST)
    assert fourth.max_iterations == 100
    assert fourth.force_cold_start
    fifth = policy.plan(REQUEST)
    assert not fifth.force_cold_start

    # budget is always clamped to the run cap (including the 8-iteration floor)
    tiny = AdaptiveRestartPolicy(max_iterations=3)
    assert tiny.plan(PolicyRequest(1, 1, 1e-6, 3, 1.5)).max_iterations == 3
    capped_run = AdaptiveRestartPolicy(max_iterations=100)
    assert capped_run.plan(PolicyRequest(1, 1, 1e-6, 2, 1.5)).max_iterations == 2
    # the floor cannot exceed a later, smaller request either
    capped_run.observe(PolicyFeedback(frame=2, iterations=1, converged=True, rel_residual=1e-9))
    assert capped_run.plan(PolicyRequest(2, 2, 1e-6, 5, 1.5)).max_iterations == 5


def test_make_policy_and_names():
    assert set(policy_names()) >= {"residual", "fixed", "adaptive"}
    assert isinstance(make_policy("residual", max_iterations=10), ResidualPolicy)
    assert isinstance(make_policy("fixed", max_iterations=10, fixed_iterations=4), FixedIterationsPolicy)
    assert isinstance(make_policy("adaptive", max_iterations=10), AdaptiveRestartPolicy)
    with pytest.raises(PolicyError):
        make_policy("learned", max_iterations=10)
    with pytest.raises(PolicyError):
        AdaptiveRestartPolicy(max_iterations=0)


def test_custom_policy_can_be_registered():
    def factory(*, max_iterations, fixed_iterations, **_):
        return ResidualPolicy()

    assert register_policy("test-custom", factory) == "test-custom"
    assert "test-custom" in policy_names()
    assert isinstance(make_policy("test-custom", max_iterations=5), ResidualPolicy)
    with pytest.raises(PolicyError):
        register_policy("test-custom", factory)
    register_policy("test-custom", factory, replace=True)
    with pytest.raises(PolicyError):
        register_policy("Bad Name", factory)
    with pytest.raises(PolicyError):
        register_policy("other", "not callable")

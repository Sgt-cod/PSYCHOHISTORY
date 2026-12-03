import pytest
from engine import probability as pr


def test_declining_series_gives_high_prob_of_further_decline():
    ys = [10 - 0.5 * i + (0.05 if i % 2 else -0.05) for i in range(12)]
    r = pr.prob_next_below_last(list(range(2010, 2022)), ys)
    assert r["p_trend"] > 0.6 and r["p_base"] > 0.7


def test_rising_series_gives_low_prob():
    ys = [1 + 0.5 * i + (0.05 if i % 2 else -0.05) for i in range(12)]
    r = pr.prob_next_below_last(list(range(2010, 2022)), ys)
    assert r["p_trend"] < 0.2


def test_monte_carlo_is_reproducible_and_close_to_analytic_for_noisy_flat_series():
    ys = [3, 3.4, 2.7, 3.2, 2.9, 3.5, 2.8, 3.1, 3.3, 2.6, 3.0, 3.4]
    a = pr.prob_next_below_last(list(range(12)), ys)
    b = pr.prob_next_below_last(list(range(12)), ys)
    assert a == b
    assert abs(a["p_trend"] - a["p_mc"]) < 0.25


def test_too_few_points_rejected():
    with pytest.raises(ValueError):
        pr.prob_next_below_last([1, 2, 3], [1, 2, 3])


def test_combine_clip_and_shrink():
    assert pr.combine(1.0, 1.0, 0.6) == 0.97 and pr.combine(0.0, 0.0, 0.6) == 0.03
    assert abs(pr.shrink_toward_half(0.9, 0.2) - 0.82) < 1e-9
    assert pr.shrink_toward_half(0.5, 0.2) == 0.5
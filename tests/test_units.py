import math

import pytest

from enzyme_discovery.curation.units import (
    log10_or_none,
    normalise_kcat,
    normalise_km,
    normalise_parameter,
    normalise_temperature,
    parse_number,
)


# README §8 worked examples
def test_readme_example_kcat_per_minute():
    assert normalise_kcat("120", "min^-1").value == pytest.approx(2.0)


def test_readme_example_km_millimolar():
    assert normalise_km("0.5", "mM").value == pytest.approx(0.0005)


@pytest.mark.parametrize(
    ("unit", "factor"),
    [
        ("s^(-1)", 1),
        ("s^-1", 1),
        ("1/s", 1),
        ("min^(-1)", 1 / 60),
        ("1/min", 1 / 60),
        ("h^-1", 1 / 3600),
    ],
)
def test_kcat_unit_spellings(unit, factor):
    r = normalise_kcat("10", unit)
    assert r.unit == "s^-1"
    assert r.value == pytest.approx(10 * factor)


@pytest.mark.parametrize(
    ("unit", "factor"),
    [
        ("M", 1),
        ("mM", 1e-3),
        ("µM", 1e-6),
        ("μM", 1e-6),
        ("uM", 1e-6),
        ("nM", 1e-9),
        ("mmol/l", 1e-3),
    ],
)
def test_km_unit_spellings(unit, factor):
    # µ (micro sign U+00B5) and μ (Greek mu U+03BC) look identical but differ.
    r = normalise_km("2", unit)
    assert r.unit == "M"
    assert r.value == pytest.approx(2 * factor)


def test_unsupported_unit_is_reported_not_guessed():
    r = normalise_km("0.4", "mg/ml")  # would need molar mass: refuse
    assert not r.ok
    assert r.reason == "unsupported_km_unit:mg/ml"


@pytest.mark.parametrize("raw", [None, "", "  ", "NaN", "n/a", "abc", float("nan")])
def test_missing_values_never_become_zero(raw):
    assert parse_number(raw) is None
    assert normalise_kcat(raw, "s^-1").value is None


def test_missing_unit():
    assert normalise_kcat("5", None).reason == "missing_unit"


def test_decimal_comma_and_scientific_notation():
    assert parse_number("1,5") == 1.5
    assert parse_number("3e-4") == pytest.approx(3e-4)


def test_out_of_scope_parameter():
    assert normalise_parameter("Vmax", "1", "U/mg").reason.startswith("parameter_type_out_of_scope")


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("25", 25.0), ("25 °C", 25.0), ("37C", 37.0), ("298.15 K", 25.0), ("30,5", 30.5)],
)
def test_temperature(raw, expected):
    r = normalise_temperature(raw)
    assert r.unit == "degC"
    assert r.value == pytest.approx(expected)


@pytest.mark.parametrize("raw", [None, "", "room temperature"])
def test_temperature_missing_or_unparseable(raw):
    assert not normalise_temperature(raw).ok


def test_log10_rejects_nonpositive():
    assert log10_or_none(100.0) == pytest.approx(2.0)
    assert log10_or_none(0.0) is None
    assert log10_or_none(-1.0) is None
    assert log10_or_none(None) is None
    assert not math.isinf(log10_or_none(1e-300))

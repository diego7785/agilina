"""The arithmetic behind the documented measurements: word error rate per language
(AGI-166) and the number of simultaneous tracks the GPU holds (AGI-167)."""

import math

import pytest

from stt.bench.measures import (
    WordErrors,
    concurrency_limit,
    normalize,
    percentile,
    total,
    word_errors,
)


def test_words_are_compared_without_case_or_punctuation_but_with_accents() -> None:
    assert normalize("¡Hoy sigo con Keycloak, y está listo!") == [
        "hoy",
        "sigo",
        "con",
        "keycloak",
        "y",
        "está",
        "listo",
    ]


def test_decomposed_and_composed_accents_are_the_same_word() -> None:
    assert normalize("esta\u0301") == normalize("está")


def test_an_exact_transcription_has_no_errors() -> None:
    errors = word_errors("Ayer terminé la integración.", "ayer terminé la integración")

    assert errors == WordErrors(0, 0, 0, 4)
    assert errors.rate == 0


def test_substitutions_deletions_and_insertions_are_counted_apart() -> None:
    assert word_errors("a b c", "a x c") == WordErrors(1, 0, 0, 3)
    assert word_errors("a b c", "a c") == WordErrors(0, 1, 0, 3)
    assert word_errors("a b c", "a b c d") == WordErrors(0, 0, 1, 3)


def test_the_alignment_is_the_minimum_one() -> None:
    errors = word_errors("la gente del equipo", "el agente del equipo")

    assert errors.errors == 2
    assert errors.rate == 0.5


def test_the_rate_of_a_language_is_over_all_its_words() -> None:
    short = WordErrors(1, 0, 0, 2)  # 50 %
    long = WordErrors(1, 0, 0, 18)  # ~6 %

    assert total([short, long]).rate == pytest.approx(2 / 20)


def test_an_empty_reference_only_has_a_rate_if_something_was_said() -> None:
    assert word_errors("", "").rate == 0
    assert word_errors("", "gracias").rate == math.inf


@pytest.mark.parametrize(
    ("values", "p", "expected"),
    [([1.0], 95, 1.0), ([1.0, 2.0, 3.0, 4.0, 5.0], 50, 3.0), ([1.0, 2.0], 95, 1.95)],
)
def test_percentiles_interpolate_between_ranks(
    values: list[float], p: float, expected: float
) -> None:
    assert percentile(values, p) == pytest.approx(expected)


def test_a_percentile_of_nothing_is_an_error() -> None:
    with pytest.raises(ValueError, match="no values"):
        percentile([], 95)


def test_the_limit_is_the_last_number_of_tracks_within_the_threshold() -> None:
    latencies = {1: [0.4, 0.5], 2: [0.6, 0.9], 4: [1.5, 1.9], 6: [2.5, 3.1], 8: [1.0]}

    assert concurrency_limit(latencies, {}, threshold_s=2.0) == 4


def test_a_failed_request_ends_the_limit_even_within_the_threshold() -> None:
    latencies = {1: [0.4], 2: [0.6], 4: [0.9]}

    assert concurrency_limit(latencies, {4: 1}, threshold_s=2.0) == 2


def test_if_not_even_one_track_fits_the_limit_is_zero() -> None:
    assert concurrency_limit({1: [2.5]}, {}, threshold_s=2.0) == 0
    assert concurrency_limit({1: []}, {}, threshold_s=2.0) == 0

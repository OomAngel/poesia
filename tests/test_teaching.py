"""Tests for the teaching voice (poesia.teaching).

The teaching voice turns deterministic ScanResults into human *why + how to
fix* lessons — pure functions, so these tests never need phonology backends
installed.
"""

from __future__ import annotations

import pytest

from poesia.phonology.base import RhymeKey, ScanResult, Stress
from poesia.teaching import (
    format_scan,
    sinalefa_pairs,
    stress_marks,
    teach_scan,
)


def _scan(
    line: str,
    count: int,
    *,
    valid: bool = True,
    pattern: tuple[Stress, ...] | None = None,
) -> ScanResult:
    return ScanResult(
        line=line,
        metrical_syllable_count=count,
        stress_pattern=pattern or (Stress.UNSTRESSED,) * count,
        is_valid=valid,
        violations=[],
        rhyme_key=RhymeKey(consonant="", assonant=""),
    )


# ── stress_marks ───────────────────────────────────────────────────────────


def test_stress_marks_render_primary_secondary_unstressed() -> None:
    pattern = (Stress.PRIMARY, Stress.UNSTRESSED, Stress.SECONDARY)
    assert stress_marks(pattern) == "S u s"


def test_stress_marks_empty_pattern() -> None:
    assert stress_marks(()) == "—"


# ── sinalefa_pairs ─────────────────────────────────────────────────────────


def test_sinalefa_pairs_detects_vowel_merger() -> None:
    pairs = sinalefa_pairs("la aurora es hermosa")
    # "la aurora" (a + a) and "aurora es" (a + e) both merge.
    assert ("la", "aurora") in pairs
    assert ("aurora", "es") in pairs


def test_sinalefa_pairs_handles_h_vowel() -> None:
    assert ("la", "hierba") in sinalefa_pairs("la hierba crece")


def test_sinalefa_pairs_empty_line() -> None:
    assert sinalefa_pairs("") == []


# ── teach_scan ─────────────────────────────────────────────────────────────


def test_teach_scan_exact_match() -> None:
    lesson = teach_scan(_scan("verso perfecto", 11), 11, language="es", form_name="soneto")
    assert lesson.on_target
    assert lesson.status == "ok"
    assert any("Exact match: 11 syllables" in m for m in lesson.messages)


def test_teach_scan_short_line_gives_delta_and_fix() -> None:
    lesson = teach_scan(_scan("verso corto", 8), 11, language="es", form_name="soneto")
    assert lesson.status == "short"
    assert lesson.target_syllables == 11
    assert any("Short by 3" in m for m in lesson.messages)
    assert any("To gain a syllable" in m for m in lesson.messages)


def test_teach_scan_over_line_gives_delta_and_fix() -> None:
    lesson = teach_scan(_scan("verso demasiado largo para la forma", 13), 11, language="es")
    assert lesson.status == "over"
    assert any("Over by 2" in m for m in lesson.messages)
    assert any("To lose a syllable" in m for m in lesson.messages)


def test_teach_scan_english_tips() -> None:
    lesson = teach_scan(
        _scan("line too long", 12), 10, language="en", form_name="sonnet_shakespearean"
    )
    assert lesson.status == "over"
    assert any("To lose a syllable" in m for m in lesson.messages)


def test_teach_scan_sinalefa_message() -> None:
    lesson = teach_scan(_scan("la aurora brilla", 6), None, language="es")
    assert lesson.sinalefas >= 1
    assert any("Sinalefa detected" in m for m in lesson.messages)


def test_teach_scan_empty_line() -> None:
    lesson = teach_scan(_scan("", 0), 11, language="es")
    assert any("Empty line" in m for m in lesson.messages)


def test_teach_scan_no_target_has_no_status() -> None:
    lesson = teach_scan(_scan("verso libre", 7), None, language="es")
    assert lesson.status == "ok"
    assert lesson.on_target


def test_teach_scan_aguda_final_word_note() -> None:
    lesson = teach_scan(_scan("viene la razón", 6), None, language="es")
    assert lesson.final_word_note is not None
    assert "aguda" in lesson.final_word_note


# ── format_scan ────────────────────────────────────────────────────────────


def test_format_scan_contains_key_lines() -> None:
    text = format_scan(_scan("la aurora brilla", 6), 7, language="es", form_name="haiku")
    assert "'la aurora brilla'" in text
    assert "Metrical syllables: 6" in text
    assert "target: 7" in text
    assert "Short by 1" in text


def test_format_scan_without_target_is_minimal() -> None:
    text = format_scan(_scan("verso suelto", 5), None, language="es")
    assert "Metrical syllables: 5" in text
    assert "target:" not in text


def test_page_language_es_and_it() -> None:
    over = teach_scan(
        _scan("verso demasiado largo para la forma", 13), 11, language="es", ui_language="es"
    )
    assert over.messages[0] == "Sobran 2 sílabas: este verso tiene 13; la medida es 11."
    assert over.messages[-1].startswith("Para perder una sílaba")
    exact = teach_scan(_scan("verso perfecto", 11), 11, language="it", ui_language="it")
    assert exact.messages == ["Esatto: 11 sillabe, la misura del verso."]
    short = teach_scan(_scan("verso corto", 10), 11, language="it", ui_language="it")
    assert short.messages[0].startswith("Manca 1 sillaba")
    assert teach_scan(_scan("", 0), 11, language="es", ui_language="es").messages == [
        "Verso vacío: escribe algo primero."
    ]


def test_english_messages_unchanged_by_default() -> None:
    lesson = teach_scan(_scan("verso perfecto", 11), 11, language="es", form_name="soneto")
    assert lesson.messages[0].startswith("Exact match: 11 syllables")


def test_a_line_that_reaches_the_target_only_by_licence_passes_and_says_so():
    pytest.importorskip("silabeador")
    from poesia.phonology.spanish import SpanishPhonology

    scan = SpanishPhonology().scan_line("y hablar aunque nadie oiga el intento.")
    assert scan.metrical_syllable_count == 10 and 11 in scan.metrical_counts
    lesson = teach_scan(scan, 11, language="es", form_name="soneto", ui_language="es")
    assert lesson.status == "ok" and lesson.licensed
    assert lesson.messages[0].startswith("Cabe con una licencia") and "11" in lesson.messages[0]
    english = teach_scan(scan, 11, language="es", form_name="soneto")
    assert english.status == "ok" and english.messages[0].startswith("Fits with a licence")


def test_a_line_no_licence_can_fit_is_still_short():
    pytest.importorskip("silabeador")
    from poesia.phonology.spanish import SpanishPhonology

    scan = SpanishPhonology().scan_line("me importa el resultado y su hechura;")
    assert 11 not in scan.metrical_counts
    lesson = teach_scan(scan, 11, language="es", form_name="soneto", ui_language="es")
    assert lesson.status == "short" and not lesson.licensed

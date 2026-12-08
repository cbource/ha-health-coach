"""Tests for the pure assessment logic."""

from __future__ import annotations

import pytest

from custom_components.health_coach.assessment import (
    Baselines,
    Metrics,
    bmi,
    build_assessment,
    build_body_line,
    build_plain_report,
    build_prompt,
    deep_sleep_label,
    format_hours_minutes,
    hrv_label,
    normalise_kind,
    rem_label,
    resting_hr_label,
    sleep_length_label,
    spo2_label,
    steps_label,
    training_label,
    vs_usual,
    weight_trend_label,
)

# A real morning that exercised every flag.
RAW = Metrics(
    sleep_min=447,
    deep_min=6,
    rem_min=98,
    resting_hr=86,
    hrv=29,
    spo2=99.3,
    weight_kg=78.7,
    body_fat_pct=22.9,
    lean_mass_kg=60.8,
    exercise_today_min=6,
    exercise_yesterday_min=46,
    weight_age_hours=1,
)
BASE = Baselines(sleep_min=494, resting_hr=78.0, hrv=48.4, weight_kg=79.2, body_fat_pct=22.9)


def test_format_hours_minutes() -> None:
    assert format_hours_minutes(447) == "7 h 27 min"
    assert format_hours_minutes(60) == "1 h 00 min"
    assert format_hours_minutes(None) == "n/a"


@pytest.mark.parametrize(
    ("minutes", "flag"),
    [(300, "sleep_short"), (419.9, "sleep_short"), (420, None), (540, None), (541, "sleep_long")],
)
def test_sleep_length_label(minutes: float, flag: str | None) -> None:
    assert sleep_length_label(minutes)[1] == flag


@pytest.mark.parametrize(
    ("pct", "flag"),
    [
        (1, "deep_sleep_very_low"),
        (7.9, "deep_sleep_very_low"),
        (8, "deep_sleep_low"),
        (12.9, "deep_sleep_low"),
        (13, None),
        (20, None),
    ],
)
def test_deep_sleep_label(pct: float, flag: str | None) -> None:
    assert deep_sleep_label(pct)[1] == flag


@pytest.mark.parametrize(("pct", "flag"), [(10, "rem_low"), (14.9, "rem_low"), (15, None)])
def test_rem_label(pct: float, flag: str | None) -> None:
    assert rem_label(pct)[1] == flag


def test_resting_hr_label() -> None:
    text, flag = resting_hr_label(86, 78)
    assert flag == "resting_hr_elevated"
    assert "ELEVATED by 8 bpm" in text
    assert resting_hr_label(70, 78)[0] == "lower than baseline (good)"
    assert resting_hr_label(80, 78) == ("about normal", None)


def test_hrv_label() -> None:
    assert hrv_label(29, 48.4)[1] == "hrv_low"
    assert hrv_label(80, 48.4) == ("HIGH (good recovery)", None)
    assert hrv_label(50, 48.4) == ("about normal", None)
    assert hrv_label(50, 0) == ("about normal", None)


def test_spo2_label() -> None:
    assert spo2_label(94.9) == ("BELOW 95%", "spo2_low")
    assert spo2_label(95) == ("normal", None)


@pytest.mark.parametrize(
    ("delta", "label"), [(0.5, "UP"), (-0.5, "DOWN"), (0.4, "STABLE"), (-0.4, "STABLE")]
)
def test_weight_trend_label(delta: float, label: str) -> None:
    assert weight_trend_label(delta) == label


@pytest.mark.parametrize(
    ("minutes", "label"),
    [
        (0, "little or no exercise"),
        (9, "little or no exercise"),
        (10, "light activity"),
        (30, "a solid training day"),
        (59, "a solid training day"),
        (60, "a big training day"),
    ],
)
def test_training_label(minutes: float, label: str) -> None:
    assert training_label(minutes) == label


def test_bmi() -> None:
    assert bmi(78.7, 182) == pytest.approx(23.76, abs=0.01)
    assert bmi(None, 182) is None
    assert bmi(78.7, None) is None
    assert bmi(78.7, 0) is None


def test_full_assessment_flags_and_lines() -> None:
    result = build_assessment(RAW, BASE, 182, days_tracked=2)
    text = "\n".join(result.lines)
    assert "Sleep length: 7 h 27 min = in the healthy 7-9 h range" in text
    assert "Deep sleep: 6 min = 1% of sleep = VERY LOW" in text
    assert "REM sleep: 98 min = 22% of sleep = normal or good" in text
    assert "ELEVATED by 8 bpm" in text
    assert "HRV: 29 ms vs 48.4 baseline = LOW" in text
    assert "Blood oxygen: 99.3% = normal" in text
    assert "BMI 23.8 = healthy range" in text
    assert "last weigh-in 1 hours ago" in text
    assert "DOWN (-0.5 kg) vs 7-day average 79.2 kg" in text
    assert "body fat 22.9% (7-day average 22.9%)" in text
    assert "lean mass 60.8 kg" in text
    assert "a solid training day" in text
    assert "hard training in the last 24 h may explain the recovery flags" in text
    assert "only 2 day(s). Treat today's values as the starting baseline" in text
    assert set(result.flags) == {
        "deep_sleep_very_low",
        "resting_hr_elevated",
        "hrv_low",
        "hard_training",
    }
    assert result.needs_doctor_note is True


def test_body_line_is_exact() -> None:
    assert (
        build_body_line(RAW, BASE, 182)
        == "Weight 78.7 kg (-0.5 vs 7-day avg 79.2) · Body fat 22.9% · Lean mass 60.8 kg · BMI 23.8"
    )


def test_body_line_without_baseline_or_height() -> None:
    line = build_body_line(Metrics(weight_kg=80, body_fat_pct=20), Baselines(), None)
    assert line == "Weight 80.0 kg · Body fat 20.0%"


def test_no_data_is_safe() -> None:
    result = build_assessment(Metrics(), Baselines(), None, days_tracked=1)
    assert result.lines == ("- Data history: 1 day(s) of tracking.",)
    assert result.flags == ()
    assert result.body_line == ""
    assert result.needs_doctor_note is False


def test_missing_baselines_say_so() -> None:
    result = build_assessment(Metrics(resting_hr=60, hrv=50), Baselines(), None, days_tracked=10)
    text = "\n".join(result.lines)
    assert "Resting heart rate: 60 bpm (no baseline yet)" in text
    assert "HRV: 50 ms (no baseline yet)" in text
    assert result.flags == ()


def test_trend_note_disappears_after_a_week() -> None:
    short = build_assessment(RAW, BASE, 182, days_tracked=6)
    long = build_assessment(RAW, BASE, 182, days_tracked=7)
    assert any("Body history" in line for line in short.lines)
    assert not any("Body history" in line for line in long.lines)


def test_training_without_recovery_flags_is_not_hard() -> None:
    result = build_assessment(
        Metrics(resting_hr=78, exercise_yesterday_min=90), Baselines(resting_hr=78), None, 3
    )
    assert "hard_training" not in result.flags
    assert "a big training day" in "\n".join(result.lines)


def test_training_today_only() -> None:
    result = build_assessment(Metrics(exercise_today_min=20), Baselines(), None, 3)
    assert "- Training: 20 min of exercise so far today" in "\n".join(result.lines)


def test_doctor_note_for_low_oxygen_alone() -> None:
    result = build_assessment(Metrics(spo2=92), Baselines(), None, 3)
    assert result.flags == ("spo2_low",)
    assert result.needs_doctor_note is True


def test_single_recovery_flag_is_not_enough_for_doctor_note() -> None:
    result = build_assessment(Metrics(resting_hr=90), Baselines(resting_hr=70), None, 3)
    assert result.flags == ("resting_hr_elevated",)
    assert result.needs_doctor_note is False


def test_prompt_daily_vs_weekly() -> None:
    result = build_assessment(RAW, BASE, 182, 2)
    daily = build_prompt("daily", result, 2)
    weekly = build_prompt("weekly", result, 2)
    assert "morning review" in daily
    assert "maximum 130 words" in daily
    assert "suggestions for today" in daily
    assert "weekly review" in weekly
    assert "maximum 200 words" in weekly
    assert "suggestions for next week" in weekly
    assert "ASSESSMENT" in daily
    assert "- Deep sleep: 6 min" in daily
    assert "worth checking in with a doctor" in daily
    assert "Do not mention doctors" not in daily


def test_prompt_forbids_doctors_when_fine() -> None:
    result = build_assessment(Metrics(spo2=99), Baselines(), None, 3)
    assert "Do not mention doctors." in build_prompt("daily", result, 3)


def test_prompt_rejects_unknown_kind() -> None:
    result = build_assessment(Metrics(), Baselines(), None, 1)
    with pytest.raises(ValueError, match="Unknown review kind"):
        build_prompt("monthly", result, 1)


def test_prompt_names_the_reason_for_the_doctor_note() -> None:
    flags = build_assessment(RAW, BASE, 182, 2)
    assert "two or more recovery values are flagged" in build_prompt("daily", flags, 2)
    oxygen = build_assessment(Metrics(spo2=92), Baselines(), None, 3)
    prompt = build_prompt("daily", oxygen, 3)
    assert "Because oxygen is below 95%" in prompt
    assert "recovery values are flagged" not in prompt


def test_prompt_forbids_unlisted_measurements() -> None:
    result = build_assessment(Metrics(spo2=99), Baselines(), None, 3)
    assert "Never mention a measurement that is not listed" in build_prompt("daily", result, 3)


DAY = Metrics(
    sleep_min=447,
    resting_hr=70,
    hrv=55,
    steps=11200,
    exercise_today_min=52,
    distance_km=8.4,
    flights=14,
    active_energy_kcal=640,
    weight_kg=78.7,
    weight_age_hours=3,
    body_fat_pct=22.9,
)
DAY_BASE = Baselines(
    sleep_min=470,
    resting_hr=71,
    hrv=52,
    weight_kg=79.2,
    steps_typical=7000,
    exercise_typical=30,
    distance_typical=5.0,
)


def test_normalise_kind() -> None:
    assert normalise_kind("sleep") == "sleep"
    assert normalise_kind("day") == "day"
    assert normalise_kind("weekly") == "weekly"
    assert normalise_kind("daily") == "sleep"  # the version 0.1 name
    with pytest.raises(ValueError, match="Unknown review kind"):
        normalise_kind("monthly")


@pytest.mark.parametrize(
    ("steps", "flag"),
    [(0, "steps_low"), (3999, "steps_low"), (4000, None), (9999, None), (10000, "steps_high")],
)
def test_steps_label(steps: float, flag: str | None) -> None:
    assert steps_label(steps)[1] == flag


def test_vs_usual() -> None:
    assert "160% of your usual 7000 (well above usual)" in vs_usual(11200, 7000)
    assert "well below usual" in vs_usual(3000, 7000)
    assert "about usual" in vs_usual(7200, 7000)
    assert vs_usual(100, None) == ""
    assert vs_usual(100, 0) == ""
    assert "usual 30 min" in vs_usual(52, 30, "min")


def test_day_assessment_is_about_the_whole_day() -> None:
    result = build_assessment(DAY, DAY_BASE, 182, 10, "day")
    text = "\n".join(result.lines)
    assert result.kind == "day"
    assert "Steps today: 11200 = HIGH (10,000 or more); 160% of your usual 7000" in text
    assert "Exercise today: 52 min = a solid training day; 173% of your usual 30 min" in text
    assert "Distance today: 8.4 km; 168% of your usual 5 km" in text
    assert "Floors climbed today: 14" in text
    assert "Active energy today: 640 kcal (rough" in text
    assert "Resting heart rate: 70 bpm vs 71.0 baseline = about normal" in text
    assert "Sleep length: 7 h 27 min" in text
    assert "Deep sleep" not in text  # only last night's length as context
    assert "Weight: 78.7 kg" in text  # weighed within the last 24 h
    assert "big_activity_day" in result.flags
    assert "steps_high" in result.flags
    assert result.body_line == ""  # the day report has no appended body line


def test_day_assessment_skips_a_stale_weigh_in() -> None:
    stale = Metrics(steps=5000, weight_kg=78.7, weight_age_hours=60)
    text = "\n".join(build_assessment(stale, Baselines(), 182, 10, "day").lines)
    assert "Weight" not in text


def test_day_assessment_without_baselines_or_data() -> None:
    result = build_assessment(Metrics(steps=2000), Baselines(), None, 1, "day")
    assert "Steps today: 2000 = LOW (under 4,000)" in "\n".join(result.lines)
    assert "usual" not in "\n".join(result.lines)
    assert result.flags == ("steps_low",)
    empty = build_assessment(Metrics(), Baselines(), None, 1, "day")
    assert empty.lines == ("- Data history: 1 day(s) of tracking.",)


def test_day_prompt() -> None:
    result = build_assessment(DAY, DAY_BASE, 182, 10, "day")
    prompt = build_prompt("day", result, 10)
    assert "an end-of-day review of today's activity" in prompt
    assert "this evening and tomorrow" in prompt
    assert "maximum 130 words" in prompt
    assert "- Steps today: 11200" in prompt
    assert "Never mention a measurement that is not listed" in prompt


def test_daily_is_an_alias_of_sleep() -> None:
    result = build_assessment(RAW, BASE, 182, 2, "daily")
    assert result.kind == "sleep"
    assert "a morning review" in build_prompt("daily", result, 2)


def test_plain_report_has_the_numbers_tips_and_disclaimer() -> None:
    result = build_assessment(RAW, BASE, 182, 2, "sleep")
    text = build_plain_report(result)
    assert "Sleep length: 7 h 27 min" in text
    assert "Deep sleep: 6 min = 1% of sleep = VERY LOW" in text
    assert "What to do:" in text
    assert "- Deep sleep was very low" in text
    assert "- Resting heart rate is above your baseline" in text
    assert "worth checking in with a doctor" in text  # two or more recovery flags
    assert text.endswith("This is not medical advice.")
    assert "- - " not in text


def test_plain_report_without_flags_has_no_tips_or_doctor_note() -> None:
    result = build_assessment(
        Metrics(sleep_min=480, resting_hr=60), Baselines(resting_hr=60), None, 9
    )
    text = build_plain_report(result)
    assert "What to do" not in text
    assert "doctor" not in text
    assert text.endswith("This is not medical advice.")


def test_plain_report_for_the_day() -> None:
    result = build_assessment(Metrics(steps=2500), Baselines(), None, 3, "day")
    text = build_plain_report(result)
    assert "Steps today: 2500 = LOW" in text
    assert "a short walk this evening or tomorrow morning" in text


def test_vs_usual_does_not_print_silly_percentages() -> None:
    text = vs_usual(46, 5.5, "min")
    assert text == "; well above your usual 6 min"
    assert "%" not in text
    assert "%" in vs_usual(3.0, 1.0)  # exactly 3x still gets a percentage


def test_day_report_ignores_flags_from_lines_it_does_not_show() -> None:
    """Deep and REM are hidden in the day report, so they must not raise flags."""
    metrics = Metrics(sleep_min=447, deep_min=6, rem_min=50, steps=8000)
    result = build_assessment(metrics, Baselines(), None, 10, "day")
    text = "\n".join(result.lines)
    assert "Sleep length" in text
    assert "Deep sleep" not in text
    assert result.flags == ()
    assert result.needs_doctor_note is False
    assert "Do not mention doctors." in build_prompt("day", result, 10)


def test_day_report_still_flags_short_sleep() -> None:
    result = build_assessment(Metrics(sleep_min=300, steps=8000), Baselines(), None, 10, "day")
    assert result.flags == ("sleep_short",)
    assert "Sleep was short" in build_plain_report(result)


@pytest.mark.parametrize(
    ("systolic", "diastolic", "flag"),
    [
        (85, 70, "bp_low"),
        (110, 55, "bp_low"),
        (119, 69, None),
        (120, 65, "bp_elevated"),
        (110, 70, "bp_elevated"),
        (134, 84, "bp_elevated"),
        (135, 80, "bp_high"),
        (125, 85, "bp_high"),
        (179, 119, "bp_high"),
        (180, 80, "bp_very_high"),
        (130, 120, "bp_very_high"),
    ],
)
def test_blood_pressure_thresholds(systolic: float, diastolic: float, flag: str | None) -> None:
    result = build_assessment(Metrics(systolic=systolic, diastolic=diastolic), Baselines(), None, 9)
    assert result.flags == ((flag,) if flag else ())
    assert result.needs_doctor_note is (flag in ("bp_high", "bp_very_high"))


def test_blood_pressure_line_report_and_prompt() -> None:
    result = build_assessment(
        Metrics(systolic=185, diastolic=100), Baselines(systolic=131, diastolic=83), None, 9
    )
    assert "185/100 mmHg = VERY HIGH (180/120 or higher); 7-day average 131/83" in result.lines[0]
    plain = build_plain_report(result)
    assert plain.startswith("IMPORTANT:")
    assert "Add one sentence on blood pressure" in build_prompt("sleep", result, 9)
    without = build_assessment(Metrics(sleep_min=450), Baselines(), None, 9)
    assert "blood pressure" not in build_prompt("sleep", without, 9).lower()
    assert without.urgent_note == ""


def test_summary_is_short_and_puts_serious_flags_first() -> None:
    result = build_assessment(RAW, BASE, 182, 9)
    assert result.summary == (
        "Sleep 7 h 27 · RHR 86 · HRV 29 · 78.7 kg\nCheck: resting HR up, HRV low, deep sleep very low"
    )
    day = build_assessment(Metrics(steps=9000, exercise_today_min=20), Baselines(), None, 9, "day")
    assert day.summary == "9000 steps · 20 min exercise\nNothing flagged."
    assert build_assessment(Metrics(), Baselines(), None, 1).summary.startswith(
        "Your report is ready."
    )

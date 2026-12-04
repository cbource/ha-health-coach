"""Pure health assessment logic.

Nothing in this module imports Home Assistant, so it can be unit tested on its
own. A small local language model is bad at interpreting raw numbers, so every
comparison and flag is computed here and the model only has to phrase them.
"""

from __future__ import annotations

from dataclasses import dataclass

# Thresholds (minutes unless stated otherwise).
SLEEP_SHORT_MIN = 420  # under 7 h
SLEEP_LONG_MIN = 540  # over 9 h
DEEP_SLEEP_VERY_LOW_PCT = 8.0
DEEP_SLEEP_LOW_PCT = 13.0
REM_LOW_PCT = 15.0
RESTING_HR_ELEVATED_BPM = 5.0
HRV_LOW_RATIO = 0.8
HRV_HIGH_RATIO = 1.2
SPO2_LOW_PCT = 95.0
WEIGHT_CHANGE_KG = 0.5
BMI_HEALTHY_MIN = 18.5
BMI_HEALTHY_MAX = 25.0
HARD_TRAINING_MIN = 45
TRAINING_LIGHT_MIN = 10
TRAINING_SOLID_MIN = 30
TRAINING_BIG_MIN = 60
TREND_MIN_DAYS = 7

KIND_DAILY = "daily"
KIND_WEEKLY = "weekly"
KINDS = (KIND_DAILY, KIND_WEEKLY)

# Flags that count towards the "worth checking with a doctor" sentence.
RECOVERY_FLAGS = frozenset(
    {
        "deep_sleep_very_low",
        "deep_sleep_low",
        "rem_low",
        "resting_hr_elevated",
        "hrv_low",
    }
)


@dataclass(frozen=True, slots=True)
class Metrics:
    """Latest readings. Anything missing is None."""

    sleep_min: float | None = None
    deep_min: float | None = None
    rem_min: float | None = None
    resting_hr: float | None = None
    hrv: float | None = None
    spo2: float | None = None
    weight_kg: float | None = None
    body_fat_pct: float | None = None
    lean_mass_kg: float | None = None
    exercise_today_min: float | None = None
    exercise_yesterday_min: float | None = None
    weight_age_hours: float | None = None


@dataclass(frozen=True, slots=True)
class Baselines:
    """Rolling averages (normally 7 days). Anything missing is None."""

    sleep_min: float | None = None
    resting_hr: float | None = None
    hrv: float | None = None
    weight_kg: float | None = None
    body_fat_pct: float | None = None


@dataclass(frozen=True, slots=True)
class Assessment:
    """The computed assessment that is handed to the language model."""

    lines: tuple[str, ...]
    flags: tuple[str, ...]
    body_line: str

    @property
    def needs_doctor_note(self) -> bool:
        """Return True when oxygen is low or two or more recovery flags are set."""
        recovery = len(RECOVERY_FLAGS.intersection(self.flags))
        return "spo2_low" in self.flags or recovery >= 2


def format_hours_minutes(minutes: float | None) -> str:
    """Format minutes as 'H h MM min'."""
    if minutes is None:
        return "n/a"
    total = round(minutes)
    return f"{total // 60} h {total % 60:02d} min"


def bmi(weight_kg: float | None, height_cm: float | None) -> float | None:
    """Return the body mass index, or None when it cannot be computed."""
    if weight_kg is None or not height_cm or height_cm <= 0:
        return None
    metres = height_cm / 100
    return weight_kg / (metres * metres)


def _num(value: float | None, digits: int = 0) -> str:
    if value is None:
        return "n/a"
    if digits == 0:
        return str(round(value))
    return f"{value:.{digits}f}"


def sleep_length_label(minutes: float) -> tuple[str, str | None]:
    """Return a label and an optional flag for the sleep length."""
    if minutes < SLEEP_SHORT_MIN:
        return "SHORT (under 7 h)", "sleep_short"
    if minutes > SLEEP_LONG_MIN:
        return "LONG (over 9 h)", "sleep_long"
    return "in the healthy 7-9 h range", None


def deep_sleep_label(pct: float) -> tuple[str, str | None]:
    """Return a label and an optional flag for the deep sleep share."""
    if pct < DEEP_SLEEP_VERY_LOW_PCT:
        return "VERY LOW (healthy is about 13-23%)", "deep_sleep_very_low"
    if pct < DEEP_SLEEP_LOW_PCT:
        return "LOW", "deep_sleep_low"
    return "normal or good", None


def rem_label(pct: float) -> tuple[str, str | None]:
    """Return a label and an optional flag for the REM share."""
    if pct < REM_LOW_PCT:
        return "LOW", "rem_low"
    return "normal or good", None


def resting_hr_label(value: float, baseline: float) -> tuple[str, str | None]:
    """Compare resting heart rate with its baseline."""
    delta = value - baseline
    if delta >= RESTING_HR_ELEVATED_BPM:
        return (
            f"ELEVATED by {round(delta)} bpm (a sign of reduced recovery, "
            "stress, illness or poor sleep)",
            "resting_hr_elevated",
        )
    if delta <= -RESTING_HR_ELEVATED_BPM:
        return "lower than baseline (good)", None
    return "about normal", None


def hrv_label(value: float, baseline: float) -> tuple[str, str | None]:
    """Compare heart rate variability with its baseline."""
    if baseline > 0 and value < baseline * HRV_LOW_RATIO:
        return "LOW (under 80% of baseline, reduced recovery)", "hrv_low"
    if baseline > 0 and value > baseline * HRV_HIGH_RATIO:
        return "HIGH (good recovery)", None
    return "about normal", None


def spo2_label(value: float) -> tuple[str, str | None]:
    """Label the blood oxygen reading."""
    if value < SPO2_LOW_PCT:
        return "BELOW 95%", "spo2_low"
    return "normal", None


def weight_trend_label(delta: float) -> str:
    """Label the weight change against the baseline."""
    if delta >= WEIGHT_CHANGE_KG:
        return "UP"
    if delta <= -WEIGHT_CHANGE_KG:
        return "DOWN"
    return "STABLE"


def training_label(minutes: float) -> str:
    """Label a day's exercise minutes."""
    if minutes < TRAINING_LIGHT_MIN:
        return "little or no exercise"
    if minutes < TRAINING_SOLID_MIN:
        return "light activity"
    if minutes < TRAINING_BIG_MIN:
        return "a solid training day"
    return "a big training day"


def _sleep_lines(m: Metrics, b: Baselines, flags: list[str]) -> list[str]:
    lines: list[str] = []
    if m.sleep_min is None:
        return lines
    label, flag = sleep_length_label(m.sleep_min)
    if flag:
        flags.append(flag)
    baseline = f"; 7-day average {format_hours_minutes(b.sleep_min)}" if b.sleep_min else ""
    lines.append(f"- Sleep length: {format_hours_minutes(m.sleep_min)} = {label}{baseline}")
    if m.deep_min is not None and m.sleep_min > 0:
        pct = m.deep_min / m.sleep_min * 100
        label, flag = deep_sleep_label(pct)
        if flag:
            flags.append(flag)
        lines.append(f"- Deep sleep: {_num(m.deep_min)} min = {_num(pct)}% of sleep = {label}")
    if m.rem_min is not None and m.sleep_min > 0:
        pct = m.rem_min / m.sleep_min * 100
        label, flag = rem_label(pct)
        if flag:
            flags.append(flag)
        lines.append(f"- REM sleep: {_num(m.rem_min)} min = {_num(pct)}% of sleep = {label}")
    return lines


def _recovery_lines(m: Metrics, b: Baselines, flags: list[str]) -> list[str]:
    lines: list[str] = []
    if m.resting_hr is not None:
        text = f"- Resting heart rate: {_num(m.resting_hr)} bpm"
        if b.resting_hr is not None:
            label, flag = resting_hr_label(m.resting_hr, b.resting_hr)
            if flag:
                flags.append(flag)
            text += f" vs {_num(b.resting_hr, 1)} baseline = {label}"
        else:
            text += " (no baseline yet)"
        lines.append(text)
    if m.hrv is not None:
        text = f"- HRV: {_num(m.hrv)} ms"
        if b.hrv is not None:
            label, flag = hrv_label(m.hrv, b.hrv)
            if flag:
                flags.append(flag)
            text += f" vs {_num(b.hrv, 1)} baseline = {label}"
        else:
            text += " (no baseline yet)"
        lines.append(text)
    if m.spo2 is not None:
        label, flag = spo2_label(m.spo2)
        if flag:
            flags.append(flag)
        lines.append(f"- Blood oxygen: {_num(m.spo2, 1)}% = {label}")
    return lines


def _body_lines(m: Metrics, b: Baselines, height_cm: float | None, days_tracked: int) -> list[str]:
    lines: list[str] = []
    if m.weight_kg is not None:
        text = f"- Weight: {_num(m.weight_kg, 1)} kg"
        index = bmi(m.weight_kg, height_cm)
        if index is not None:
            if BMI_HEALTHY_MIN <= index < BMI_HEALTHY_MAX:
                band = "healthy range"
            elif index >= BMI_HEALTHY_MAX:
                band = "above the healthy range"
            else:
                band = "below the healthy range"
            text += f" (BMI {index:.1f} = {band})"
        if m.weight_age_hours is not None:
            text += f"; last weigh-in {round(m.weight_age_hours)} hours ago"
        if b.weight_kg is not None:
            delta = m.weight_kg - b.weight_kg
            text += (
                f"; {weight_trend_label(delta)} ({delta:+.1f} kg) vs "
                f"7-day average {_num(b.weight_kg, 1)} kg"
            )
        lines.append(text)
    composition = []
    if m.body_fat_pct is not None:
        text = f"body fat {_num(m.body_fat_pct, 1)}%"
        if b.body_fat_pct is not None:
            text += f" (7-day average {_num(b.body_fat_pct, 1)}%)"
        composition.append(text)
    if m.lean_mass_kg is not None:
        composition.append(f"lean mass {_num(m.lean_mass_kg, 1)} kg")
    if composition:
        lines.append("- Body composition: " + ", ".join(composition))
    if lines and days_tracked < TREND_MIN_DAYS:
        lines.append(
            f"- Body history: only {days_tracked} day(s). Treat today's values "
            "as the starting baseline and make NO claims about weight or body "
            "fat trends."
        )
    return lines


def _training_lines(m: Metrics, flags: list[str]) -> list[str]:
    if m.exercise_yesterday_min is None and m.exercise_today_min is None:
        return []
    parts = []
    if m.exercise_today_min is not None:
        parts.append(f"{_num(m.exercise_today_min)} min of exercise so far today")
    text = "- Training: " + ", ".join(parts) if parts else "- Training:"
    if m.exercise_yesterday_min is not None:
        label = training_label(m.exercise_yesterday_min)
        sep = "; " if parts else " "
        text += (
            f"{sep}highest daily exercise total in the last 24 h: "
            f"{_num(m.exercise_yesterday_min)} min = {label}"
        )
        recovery = RECOVERY_FLAGS.intersection(flags)
        if m.exercise_yesterday_min >= HARD_TRAINING_MIN and (
            "resting_hr_elevated" in recovery or "hrv_low" in recovery
        ):
            flags.append("hard_training")
            text += "; hard training in the last 24 h may explain the recovery flags"
    return [text]


def build_body_line(m: Metrics, b: Baselines, height_cm: float | None) -> str:
    """Return the exact one-line body summary appended after the AI text."""
    parts: list[str] = []
    if m.weight_kg is not None:
        text = f"Weight {_num(m.weight_kg, 1)} kg"
        if b.weight_kg is not None:
            text += f" ({m.weight_kg - b.weight_kg:+.1f} vs 7-day avg {_num(b.weight_kg, 1)})"
        parts.append(text)
    if m.body_fat_pct is not None:
        parts.append(f"Body fat {_num(m.body_fat_pct, 1)}%")
    if m.lean_mass_kg is not None:
        parts.append(f"Lean mass {_num(m.lean_mass_kg, 1)} kg")
    index = bmi(m.weight_kg, height_cm)
    if index is not None:
        parts.append(f"BMI {index:.1f}")
    return " · ".join(parts)


def build_assessment(
    metrics: Metrics,
    baselines: Baselines,
    height_cm: float | None,
    days_tracked: int,
) -> Assessment:
    """Compute every comparison and flag the language model will phrase."""
    flags: list[str] = []
    lines: list[str] = []
    lines += _sleep_lines(metrics, baselines, flags)
    lines += _recovery_lines(metrics, baselines, flags)
    lines += _body_lines(metrics, baselines, height_cm, days_tracked)
    lines += _training_lines(metrics, flags)
    lines.append(f"- Data history: {days_tracked} day(s) of tracking.")
    return Assessment(
        lines=tuple(lines),
        flags=tuple(flags),
        body_line=build_body_line(metrics, baselines, height_cm),
    )


def build_prompt(kind: str, assessment: Assessment, days_tracked: int) -> str:
    """Build the instruction handed to the AI Task entity."""
    if kind not in KINDS:
        msg = f"Unknown review kind: {kind}"
        raise ValueError(msg)
    daily = kind == KIND_DAILY
    words = 130 if daily else 200
    when = "today" if daily else "next week"
    header = (
        f"You are a concise, supportive health coach writing a "
        f"{'morning' if daily else 'weekly'} review. Use only the ASSESSMENT "
        f"below. Plain text, no markdown, no headings, maximum {words} words: "
        "one sentence on sleep, one on recovery (resting heart rate and HRV, "
        "mentioning the training line if there is one), one or two on weight and "
        "body composition (an exact body summary line with the numbers is "
        "appended automatically, so just say in words how the weight compares "
        f"with the 7-day average; if the history is under {TREND_MIN_DAYS} days, "
        "call today's values the starting baseline and make no trend claims), "
        f"then two concrete suggestions for {when} limited to training "
        "intensity, sleep habits, hydration and stress. No nutrition, "
        "supplement or medication advice. "
    )
    if assessment.needs_doctor_note:
        reason = (
            "oxygen is below 95%"
            if "spo2_low" in assessment.flags
            else "two or more recovery values are flagged"
        )
        header += (
            f"Because {reason}, add one sentence that it is worth checking in "
            "with a doctor if it persists. "
        )
    else:
        header += "Do not mention doctors. "
    header += (
        "Never mention a measurement that is not listed in the assessment (for "
        "example blood pressure). This is not medical advice."
    )
    body = "\n".join(assessment.lines)
    return (
        f"{header}\n\nASSESSMENT (already computed; base every statement on "
        f"these lines and do not reinterpret raw numbers):\n{body}"
    )

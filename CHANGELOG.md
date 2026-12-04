# Changelog

## 0.1.1

Fixes found by the first run on a real Home Assistant.

- The history length now comes from the recorder (days of real data), not from when the integration was installed, so existing data is not treated as "day 1".
- The doctor sentence says precisely why it is added (low oxygen, or two or more flagged recovery values).
- The prompt tells the model never to mention a measurement that is not in the assessment (a small model once invented "blood pressure").

## 0.1.0

First release.

- Config flow: map your health sensors, pick an AI Task entity, optional notify action.
- Options flow: schedule (daily 08:30, weekly Sunday 18:00), notification, height.
- Computed assessment with rolling 7-day baselines read from long-term statistics.
- `health_coach.generate_review` action (with `dry_run`), `health_coach_review` event.
- `sensor.health_coach_latest_review` that survives restarts.
- New icon (SVG sources in `docs/brand`, rendered with `scripts/make_icon.py`) and a GitHub social preview image.
- Test suite plus hassfest and HACS action workflows.

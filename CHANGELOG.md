# Changelog

## 0.1.0

First release.

- Config flow: map your health sensors, pick an AI Task entity, optional notify action.
- Options flow: schedule (daily 08:30, weekly Sunday 18:00), notification, height.
- Computed assessment with rolling 7-day baselines read from long-term statistics.
- `health_coach.generate_review` action (with `dry_run`), `health_coach_review` event.
- `sensor.health_coach_latest_review` that survives restarts.
- New icon (SVG sources in `docs/brand`, rendered with `scripts/make_icon.py`) and a GitHub social preview image.
- Test suite plus hassfest and HACS action workflows.

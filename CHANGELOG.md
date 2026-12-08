# Changelog

## 0.7.0

- **More readings on the page:** awake time, core sleep, breathing rate, live and walking heart rate, VO2 max and a second (bathroom) scale, with graphs for breathing rate and VO2 max. On update, those found on the same phone as your sleep sensor are added once; the scale you choose yourself. The reports are unchanged.

## 0.6.0

- **New page layout** with three tabs: *Metrics* (grouped columns, coloured icon tiles with small graphs, a sleep summary; tap a tile for details), *Trends* and *Reports*. Follows your theme.

## 0.5.0

- **Trend graphs on the Health Coach page:** sleep, resting heart rate, HRV, blood oxygen, blood pressure, steps and exercise over 30 days; weight and body fat over 90 days. Drawn from Home Assistant's long-term statistics, for the sensors you mapped.

## 0.4.0

- **Health Coach page, added automatically.** A sidebar page shows each mapped measurement as good (green), watch (amber) or check (red), with the latest reports and a *Write now* button. Nothing to paste or configure. Administrators only by default; change it under *Configure*.
- New `sensor.health_coach_overview` with the worst current rating, and every rating in its attributes, for your own dashboards.
- Body fat, lean mass, distance, floors and active energy are shown but not rated (body fat ranges depend on sex and age).
- Documentation: an optional traffic-light (green, amber, red) dashboard section in `docs/examples/`.

## 0.3.0

- **Blood pressure** (optional systolic and diastolic sensors), labelled with home thresholds: normal under 120/70, elevated up to 135/85, high from 135/85 (2024 ESC guideline), low under 90/60 (NHS), very high from 180/120 with a fixed urgent warning that the AI model never words or omits.
- **Short phone notification.** The phone app now gets a few lines (key numbers and what to check) and tapping it opens the full report. Email and other notifiers still get the full report. Change it under *AI, notifications and height*.
- **Fixed:** tapping a notification on Android did nothing, because only the iOS link key was sent.
- **Notify entities** (for example an SMTP email entity) now work, besides notify actions.

## 0.2.1

Fixes found by running the day report on real data.

- The day report no longer counts flags from sleep lines it does not show (deep and REM). Before, it could tell the model "two or more recovery values are flagged, mention a doctor" about values the report never listed.
- README screenshots: illustrations drawn with example data (no personal data), with the script that generates them.
- A "usual day" (steps, exercise, distance) now needs at least 3 complete days of data, and a ratio above 300% is described as "well above your usual" instead of a silly percentage.

## 0.2.0

- **Sleep report after you wake up.** It is written when new sleep data arrives inside a window (05:00 to 10:00 by default), after a short wait so other sensors can sync, at most once a day. If no new sleep data arrived by the latest time it is written anyway. This replaces the fixed-time "daily" review (an existing entry is migrated; `daily` still works as a name for the sleep report).
- **Day report at the end of the day** (21:30 by default): steps, exercise, distance and floors against your usual days, recovery signals, last night's sleep, and advice for the evening and tomorrow.
- **Choose your sensors** in the setup and, at any time, in the options (new menu: sensors, reports and schedule, AI/notifications/height). Added optional steps, distance, floors climbed and active energy sensors. Only the sensors you map are used. Setup pre-fills a sensor when exactly one clearly matches.
- **AI is optional.** Without an AI Task entity, or if it fails, you get a rule-based report with fixed advice. The result says whether AI was used (`ai_used`, `ai_error`).
- **Works with other health platforms.** Every value is converted from the sensor's own unit (grams, pounds, hours, metres, ...). Sensor patterns cover the Companion app (Apple Health and Android Health Connect) and Home Assistant's Google Health integration. Not tested on Android or Google Health hardware.
- One sensor per report kind (`sleep_report`, `day_report`, `weekly_report`) besides `latest_review`, all restored after a restart.
- Reports already written today are remembered across restarts.
- Notification titles are now "Sleep report", "Day report" and "Weekly report".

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

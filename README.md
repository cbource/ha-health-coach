# Health Coach for Home Assistant

![Health Coach](https://raw.githubusercontent.com/cbource/ha-health-coach/main/docs/brand/social-preview.png)

[![Validate](https://github.com/cbource/ha-health-coach/actions/workflows/validate.yml/badge.svg)](https://github.com/cbource/ha-health-coach/actions/workflows/validate.yml)
[![Tests](https://github.com/cbource/ha-health-coach/actions/workflows/tests.yml/badge.svg)](https://github.com/cbource/ha-health-coach/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Get the health reports that paid wellness apps charge a subscription for, delivered by **your own Home Assistant**, optionally written by **your own AI model**. Nothing leaves your home unless you point it at a cloud model.

Health Coach reads the health sensors you already have in Home Assistant, compares them with your own 7-day averages, and writes three kinds of report:

| Report | When | What it covers |
| --- | --- | --- |
| **Sleep report** | After you wake up | Last night's sleep (length, deep, REM), recovery (resting heart rate, HRV, blood oxygen), weight and body composition, yesterday's training |
| **Day report** | End of day (21:30 by default) | Your whole day: steps, exercise, distance and floors against your usual, recovery signals, last night's sleep, and what to do this evening and tomorrow |
| **Weekly report** | Sunday evening | The longer view |

Each report is stored in its own sensor for dashboards and, if you want, sent to your phone.

![How Health Coach works](https://raw.githubusercontent.com/cbource/ha-health-coach/main/docs/pipeline.svg)

## Works with your health platform

Health Coach does not talk to any health service itself. You pick the Home Assistant **sensors** to use, so it works with whatever fills them. Every value is converted using the sensor's own unit (kilograms or grams or pounds, minutes or hours, kilometres or metres), so the source does not have to match.

| Source | How it gets into Home Assistant | Status |
| --- | --- | --- |
| **Apple Health** (iPhone, Apple Watch, Withings, Eufy, Freeletics and anything else that writes to Apple Health) | Home Assistant Companion app, Apple Health sensors | Used daily by the author |
| **Google Health** (Fitbit, Pixel Watch), **no Android phone needed** | Home Assistant's own [Google Health integration](https://www.home-assistant.io/integrations/google_health/) (2026.8 and newer): cloud API, your own Google Cloud OAuth client, polled every 15 minutes (activity) to an hour (sleep, body) | Sensor names and units checked against the docs, **not tested** (the author has no Fitbit or Pixel Watch) |
| **Android Health Connect** (Google Health app, Garmin, Samsung and others write to it) | Home Assistant Companion app for Android, [Health Connect sensors](https://companion.home-assistant.io/docs/core/sensors/) | Sensor names and units checked against the docs, **not tested** (the author has no Android device) |
| Anything else | Any sensor with a numeric state | Works the same way |

Things to know when you use a non-Apple source:

- **Units differ and are handled.** Health Connect reports weight and lean mass in grams and distance in metres; Health Coach converts them.
- **Health Connect has no exercise-minutes sensor.** Leave that field empty; the day report still covers steps, distance and floors. With the Google Health integration, "Active zone minutes" is the closest match.
- **Heart-rate variability and oxygen** depend on what your device records and what the platform exposes. Anything you do not map is simply left out of the reports.
- **Sleep timing.** The sleep report is written when new sleep data arrives, so it is as timely as your platform's sync (immediate on the Companion app, up to an hour with the Google Health integration).

If you try it with Google Health or Health Connect, please open an issue with what worked and what did not.

## AI is optional

- **With an [AI Task](https://www.home-assistant.io/integrations/ai_task/) entity** (a local model such as [Ollama](https://www.home-assistant.io/integrations/ollama/) is recommended for privacy), the model phrases the report in plain language.
- **Without one**, or if the model fails, you get a **rule-based report**: the computed numbers and flags followed by short, fixed advice for whatever was flagged. It is just as accurate; it is less chatty.

Either way the numbers and flags are computed by Health Coach, never by the model. Small local models (4 billion parameters and below) are fluent but unreliable at reading raw numbers (one called 6 minutes of deep sleep "higher than typical"), so Health Coach does the arithmetic and judgement:

- sleep length, deep and REM share compared with healthy ranges
- resting heart rate and HRV compared with your own 7-day baseline
- blood oxygen, BMI, weight change, steps and exercise compared with your usual days
- flags such as `VERY LOW`, `ELEVATED`, `LOW`, and a rule that only mentions seeing a doctor when oxygen is low or two or more recovery flags are raised
- no trend claims about weight or body fat in the first 7 days

## Requirements

- Home Assistant **2026.10** or newer.
- At least one health sensor with a numeric state. For rolling averages the sensors should have a `state_class` (long-term statistics), which the Companion app's health sensors do.
- Optional: an AI Task entity, and a notify action for your phone.

## Installation

### Home Assistant Marketplace (2026.11 and newer)

1. Open **Settings > Marketplace**.
2. Search for **Health Coach** (once it is in the catalog) or use **Add from link** with `https://github.com/cbource/ha-health-coach`.
3. Install it. A new integration loads without a restart; an update of a loaded one needs a restart.

### HACS (before 2026.11)

1. In HACS choose **Custom repositories** and add `https://github.com/cbource/ha-health-coach` as an **Integration**.
2. Install **Health Coach** and restart Home Assistant.

### Manual

Copy `custom_components/health_coach` into your `config/custom_components` folder and restart.

## Configuration

Add the integration with **Settings > Devices & services > Add integration > Health Coach**.

**Choose your sensors.** The form is pre-filled when exactly one sensor clearly matches (for example `sensor.<phone>_sleep_duration`); with two phones it asks you instead of guessing. Pick only what you have:

| Sensor | Used for |
| --- | --- |
| Sleep duration, deep sleep, REM sleep | Sleep report, and detecting that you woke up |
| Resting heart rate, HRV, blood oxygen | Recovery, in every report |
| Weight, body fat, lean body mass | Body composition, in the sleep and weekly reports |
| Exercise minutes, steps, distance, floors climbed (daily totals that reset at midnight) | Day report, training in the sleep report |
| Active energy (daily total) | Day report, shown as a rough number because some platforms count one workout twice |

You also choose an optional AI Task entity, your height (for BMI) and an optional notify action such as `notify.mobile_app_your_phone`.

**Change anything later** with the integration's **Configure** button, which opens a menu:

- **Choose health sensors**: add, change or remove sensors at any time.
- **Reports and schedule**: switch each report on or off and set its times.
- **AI, notifications and height**: set or clear the AI Task entity (clear it for rule-based reports), notifications, and a link to open when you tap the notification.

### When the reports run

- **Sleep report.** When new sleep data arrives between the earliest time (05:00) and the latest time (10:00), Health Coach waits a few minutes (10 by default) so your watch and phone can sync heart rate, HRV and weight, then writes the report. If no new sleep data arrived by the latest time, it writes the report with what exists. Written at most once a day.
- **Day report.** At 21:30, if steps or exercise have data. Once a day.
- **Weekly report.** On Sunday at 18:00. Once a week.

"Once a day" is remembered across restarts, so restarting Home Assistant never repeats a report.

## Using it

### The report sensors

| Sensor | Holds |
| --- | --- |
| `sensor.health_coach_sleep_report` | The latest sleep report |
| `sensor.health_coach_day_report` | The latest day report |
| `sensor.health_coach_weekly_report` | The latest weekly report |
| `sensor.health_coach_latest_review` | The latest report of any kind |

The state is when the report was written. The attributes hold `text`, `kind`, `body_line`, the computed `assessment` lines, the raised `flags`, `ai_used` and `ai_error` (why the AI was skipped, if it was). They survive restarts.

Show them on a dashboard with Markdown cards:

```yaml
type: markdown
content: >
  {{ state_attr('sensor.health_coach_sleep_report', 'text') }}
```

### The `health_coach.generate_review` action

| Field | Meaning |
| --- | --- |
| `kind` | `sleep` (default), `day` or `weekly`. `daily`, the version 0.1 name, still works and means `sleep` |
| `notify` | Override the notification setting for this run |
| `dry_run` | Return the assessment and prompt only: no model call, nothing stored or sent |
| `config_entry_id` | Needed only with more than one Health Coach |

The action returns the report (or, for a dry run, the assessment and prompt) as response data. Try a dry run first to see exactly what Health Coach computed from your sensors.

### The `health_coach_review` event

Fired after every report with the same data as the action response, for your own automations (read it out on a speaker, log it, and so on).

## Privacy

- All data stays in your Home Assistant. The only outside call is to the AI Task entity **you** choose, if any. Pick a local model, or none, and nothing leaves your network.
- Health Coach has no cloud service, no account and no telemetry.
- Report text and the assessment are stored in the sensors' state history like any other attribute. Exclude the report sensors from the recorder if you do not want a history of them.
- Home Assistant has no per-entity permissions. Anyone who can open your Home Assistant can see these sensors.

## Limitations

- Health Coach is **not a medical device**. Reports are general wellness feedback and are not medical advice.
- It reads **daily totals**. It cannot see individual workouts (type, duration, heart rate during a workout) because the Companion app does not expose them.
- Apple Health can **double-count** the same workout recorded by two sources (for example a training app and a smartwatch), which inflates active energy. That is why active energy is optional and labelled rough.
- Baselines come from Home Assistant's long-term statistics, so they need a few days of data. Until then the reports say "no baseline yet".
- A small local model can still word things oddly. A larger model gives better prose; the numbers and flags are the same either way.
- Google Health and Android Health Connect support is based on the documentation, not on a real device. See the table above.

## Development

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt
ruff check . && ruff format --check .
pytest --cov
```

The test suite covers the pure assessment logic, unit conversion, sensor suggestions, the statistics helpers, the config and options flows, setup and migration, the service, the sensors, the wake-up trigger and schedules, notifications, the AI fallback and error paths, plus checks that mirror the Marketplace, HACS action and hassfest rules and a guard against committing personal data. GitHub Actions run hassfest, the HACS action and the tests on every push and pull request.

## Disclaimer

This is a community project and is not affiliated with, endorsed by or supported by Apple, Google, Withings, Eufy, Freeletics or the Home Assistant project. Marketplace projects are not tested or audited by the Home Assistant project.

## License

[MIT](LICENSE)

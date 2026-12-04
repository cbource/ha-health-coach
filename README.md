# Health Coach for Home Assistant

<img src="https://raw.githubusercontent.com/cbource/ha-health-coach/main/custom_components/health_coach/brand/icon.png" alt="Health Coach icon" width="96" align="right">

[![Validate](https://github.com/cbource/ha-health-coach/actions/workflows/validate.yml/badge.svg)](https://github.com/cbource/ha-health-coach/actions/workflows/validate.yml)
[![Tests](https://github.com/cbource/ha-health-coach/actions/workflows/tests.yml/badge.svg)](https://github.com/cbource/ha-health-coach/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

Get the daily and weekly health review that paid wellness apps charge a subscription for, written by **your own AI model** and delivered by **your own Home Assistant**. Nothing leaves your home unless you point it at a cloud model.

Health Coach reads the health sensors you already have in Home Assistant (for example the Apple Health sensors of the Companion app: sleep stages, resting heart rate, HRV, blood oxygen, weight, body fat, exercise minutes), compares them with your own 7-day averages, and asks an [AI Task](https://www.home-assistant.io/integrations/ai_task/) entity to write a short, plain-language review. The result is stored in a sensor for your dashboards and, if you want, sent to your phone.

![How Health Coach works](https://raw.githubusercontent.com/cbource/ha-health-coach/main/docs/pipeline.svg)

## Why the numbers are computed, not "understood"

Small local models (4 billion parameters and below) are fluent but unreliable at reading raw numbers: given "deep sleep 6 minutes" one called it "higher than typical" and another invented a weight trend from two days of data. So Health Coach does all the arithmetic and judgement itself:

- sleep length, deep and REM share compared with healthy ranges
- resting heart rate and HRV compared with your own 7-day baseline
- blood oxygen, BMI, weight change, training load (yesterday's exercise minutes)
- flags such as `VERY LOW`, `ELEVATED`, `LOW`, and a rule that only mentions seeing a doctor when oxygen is low or two or more recovery flags are raised
- no trend claims about weight or body fat in the first 7 days

The model only has to phrase those pre-computed lines. An exact one-line body summary (weight, change, body fat, lean mass, BMI) is appended after the model's text so the numbers are never paraphrased wrongly.

## Requirements

- Home Assistant **2026.10** or newer.
- An **AI Task** entity: a local model (for example the [Ollama](https://www.home-assistant.io/integrations/ollama/) integration) is recommended for privacy.
- Health sensors with numeric states. The Companion app's Apple Health sensors work out of the box; any other sensors work too. For rolling averages the sensors should have a `state_class` (long-term statistics), which the Apple Health sensors do.

## Installation

### Home Assistant Marketplace (2026.11 and newer)

1. Open **Settings > Marketplace**.
2. Search for **Health Coach** (once it is in the catalog) or use **Add from link** with `https://github.com/cbource/ha-health-coach`.
3. Install it and restart Home Assistant if asked.

### HACS (before 2026.11)

1. In HACS choose **Custom repositories** and add `https://github.com/cbource/ha-health-coach` as an **Integration**.
2. Install **Health Coach** and restart Home Assistant.

### Manual

Copy `custom_components/health_coach` into your `config/custom_components` folder and restart.

## Configuration

Add the integration with **Settings > Devices & services > Add integration > Health Coach**, then:

| Field | Required | What to pick |
| --- | --- | --- |
| Sleep duration | yes | Sensor with last night's sleep in minutes |
| Deep sleep, REM sleep | no | Sleep stage sensors in minutes |
| Resting heart rate, HRV, blood oxygen | no | Matching sensors |
| Weight, body fat, lean body mass | no | Scale sensors (kg, %, kg) |
| Exercise minutes | no | A daily running total (resets at midnight) |
| AI Task entity | yes | The model that writes the review |
| Height | yes | Used for BMI |
| Notify action | no | For example `notify.mobile_app_your_phone` |

Leave out any sensor you do not have; the review simply skips that part. Use the integration's **Configure** button afterwards to change the AI Task entity, the schedule, the notification and a link to open when you tap the notification.

By default a daily review runs at **08:30** (only once the sleep sensor has data) and a longer weekly review on **Sunday at 18:00**. Both can be switched off or moved.

## Using it

### The review sensor

`sensor.health_coach_latest_review` has the time of the latest review as its state. Its attributes hold `text`, `kind` (`daily` or `weekly`), `body_line`, the computed `assessment` lines and the raised `flags`. It survives restarts.

Show it on a dashboard with a Markdown card:

```yaml
type: markdown
content: >
  {{ state_attr('sensor.health_coach_latest_review', 'text') }}
```

### The `health_coach.generate_review` action

| Field | Meaning |
| --- | --- |
| `kind` | `daily` (default) or `weekly` |
| `notify` | Override the notification setting for this run |
| `dry_run` | Return the assessment and prompt only: no model call, nothing stored or sent |
| `config_entry_id` | Needed only with more than one Health Coach |

The action returns the review (or, for a dry run, the assessment and prompt) as response data, so you can use it in scripts and automations.

### The `health_coach_review` event

Fired after every review with the same data as the action response, for your own automations (read it out on a speaker, log it, and so on).

## Privacy

- All data stays in your Home Assistant. The only outside call is to the AI Task entity **you** choose. Pick a local model and nothing leaves your network.
- Health Coach has no cloud service, no account and no telemetry.
- Review text and the assessment are stored in the sensor's state history like any other attribute. Exclude `sensor.health_coach_latest_review` from the recorder if you do not want a history of them.
- Home Assistant has no per-entity permissions. Anyone who can open your Home Assistant can see these sensors.

## Limitations

- Health Coach is **not a medical device**. Reviews are general wellness feedback written by an AI model and are not medical advice.
- It reads **daily totals**. It cannot see individual workouts (type, duration, heart rate during a workout) because the Companion app does not expose them.
- Apple Health can **double-count** the same workout recorded by two sources (for example a training app and a smartwatch), which can briefly inflate active energy. Health Coach therefore uses exercise minutes, not active energy.
- Baselines come from Home Assistant's long-term statistics, so they need a few days of data. Until then the review says "no baseline yet".
- A small local model can still word things oddly. A larger model gives better prose; the numbers and flags are the same either way.

## Development

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt
ruff check . && ruff format --check .
pytest --cov
```

The test suite covers the pure assessment logic, the statistics helpers, the config and options flows, setup, the service, the sensor, scheduling, notifications and error paths, plus checks that mirror the Marketplace, HACS action and hassfest rules and a guard against committing personal data. GitHub Actions run hassfest, the HACS action and the tests on every push and pull request.

## Disclaimer

This is a community project and is not affiliated with, endorsed by or supported by Apple, Withings, Eufy, Freeletics or the Home Assistant project. Marketplace projects are not tested or audited by the Home Assistant project.

## License

[MIT](LICENSE)

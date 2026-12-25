# Instructions for AI agents

These rules apply to every AI agent or assistant that works with this repository or opens issues, pull requests or discussions in it.

## Issues

- Open an issue only with one of the issue forms, [bug report](.github/ISSUE_TEMPLATE/bug_report.yml) or [device support](.github/ISSUE_TEMPLATE/device_support.yml)
- Without the GitHub UI, write the body with every heading of the form (`### ...`) in the same order, and fill in every required field
- Issues without the form are closed automatically
- Feature ideas are not issues, open them in [Discussions | Ideas](https://github.com/Vaskivskyi/ha-asusrouter/discussions/new?category=ideas)

## AI use

- Fill in the AI use field truthfully, and say that the text was written by AI
- Report only facts the user checked, e.g. device model, firmware, versions, diagnostics, logs. No guessed causes or fixes

## Facts, not guesses

- Never guess what a device value, nvram key or flag means. Check the firmware source or the router web panel, or say that it is unknown
- Show the real raw strings and values the device returns, not a summary of them
- When device data is ambiguous, follow what the router web panel shows
- No claims about performance without a measurement
- Never post passwords, tokens, serial numbers, public IPs or MAC addresses. Diagnostics of the integration are already redacted, logs are not

## Pull requests

- Fill in the pull request template, including the AI use part
- Never tick **I fully understand the code**, only a human may do it. Leave it unticked, keep the line, and ask the user to read the code before the pull request is opened, and to tick it only if they fully understand the code
- One change per pull request, based on `dev`
- Keep the change small and in the module it belongs to. No drive-by refactors or reformatting
- Run `uv sync --all-groups`, then `uv run prek run --all-files` and `uv run pytest`. Coverage must stay at 100%

## Code

- The integration only maps the data of the [AsusRouter library](https://github.com/Vaskivskyi/asusrouter) to Home Assistant. Data processing belongs in the library, not here
- One update interval of 30 seconds for all data, no interval options
- Python 3.14.2+, every module starts with `from __future__ import annotations`, fully typed (mypy strict)
- Public types start with `AR`, async functions with `async_`
- Entity names and texts come from `translations/en.json`, never hardcoded strings
- Docstrings are one line. Comments are rare, short and say why, not what
- Tests mirror the module structure, one test per function, no real device identifiers

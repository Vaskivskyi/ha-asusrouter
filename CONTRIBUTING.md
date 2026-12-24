# Contributing to HA-AsusRouter

This document describes the basics of contributing to the **HA-AsusRouter** project.

## Issues and ideas

- Open issues only with the [issue forms](https://github.com/Vaskivskyi/ha-asusrouter/issues/new/choose). Issues opened without a form, e.g. through the API, are closed automatically
- Feature ideas go to [Discussions | Ideas](https://github.com/Vaskivskyi/ha-asusrouter/discussions/new?category=ideas)
- If AI helped to write an issue or a pull request, say so in the AI use field

This project uses [uv](https://github.com/astral-sh/uv), [prek](https://github.com/j178/prek), and [Visual Studio Code](https://code.visualstudio.com/).

Please follow these guidelines for a smooth development experience.

---

## Development Environment Setup

1. **Clone the repository**

   ```sh
   git clone https://github.com/Vaskivskyi/ha-asusrouter.git
   cd ha-asusrouter
   ```

2. **Python Virtual Environment**

   - The project uses a `.venv` in the root directory.
   - Create it with:
     ```sh
     uv venv
     ```
   - In VS Code, select the interpreter from `.venv` via the Command Palette:
     `Python: Select Interpreter`.

3. **Install dependencies**

   - Install all dependencies with:
     ```sh
     uv sync --all-groups
     ```

4. **Install the prek hooks**

   - prek comes with the dev dependencies. Set up the hooks:
     ```sh
     uv run prek install
     ```
   - (Optional but recommended) Run on all files to check/fix the codebase:
     ```sh
     uv run prek run --all-files
     ```
   - **Note:** All commits will be checked by the prek hooks. You must fix any issues before committing.

5. **VS Code Workspace**

   - The `.vscode` folder is versioned and contains:
     - **Recommended extensions** (`extensions.json`)
     - **Editor settings example** (`settings.example.json`)
     - **Common tasks** (`tasks.json`)
   - VS Code should prompt you to install recommended extensions on open.

---

## Recommended VS Code Extensions

These are listed in `.vscode/extensions.json` and will be suggested automatically:

- [Ruff](https://marketplace.visualstudio.com/items?itemName=charliermarsh.ruff) (`charliermarsh.ruff`)
- [Prettier - Code formatter](https://marketplace.visualstudio.com/items?itemName=esbenp.prettier-vscode) (`esbenp.prettier-vscode`)
- [Python](https://marketplace.visualstudio.com/items?itemName=ms-python.python) (`ms-python.python`)

---

## Recommended VS Code Settings

These are already included in `.vscode/settings.example.json`:

```jsonc
{
  "editor.formatOnSave": true,
  "[python]": {
    "editor.codeActionsOnSave": {
      "source.fixAll": "explicit",
      "source.organizeImports": "explicit"
    },
    "editor.defaultFormatter": null
  },
  "python.analysis.typeCheckingMode": "basic",
  "mypy-type-checker.args": ["--config-file=${workspaceFolder}/mypy.ini"],
  "mypy-type-checker.interpreter": [
    "${workspaceFolder}/.venv/Scripts/python.exe", // Windows path
    "${workspaceFolder}/.venv/bin/python" // Unix-like path
  ],
  "python-envs.defaultEnvManager": "ms-python.python:venv",
  "python-envs.pythonProjects": [],
  "ruff.configuration": "${workspaceFolder}/pyproject.toml",
  "ruff.path": [
    "${workspaceFolder}/.venv/Scripts/ruff.exe", // Windows path
    "${workspaceFolder}/.venv/bin/ruff" // Unix-like path
  ]
}
```

**You need to use ONLY a single mypy interpreter path and single ruff path depending on your OS.**

---

## Code Style, Linting and Checks

- **Ruff** is used for linting and formatting.
  Code style is enforced automatically via prek and VS Code settings.
- **mypy** is used for type checking.
- **prek** is required for all commits.
  You must run `uv run prek install` after cloning (see setup above) to ensure all commits are checked locally.
  PRs that do not pass the prek checks will be blocked until they are fixed.

---

## README

`README.md` is generated - never edit it directly. Edit the sources in `readme/` and run:

```sh
uv run python scripts/build_readme.py
```

The prek hook does this for you; CI fails if the result is out of date.

- `readme/sections/` - prose owned by this repository.
- `readme/shared/` and `scripts/build_readme.py` - mirrored from
  [asusrouter](https://github.com/Vaskivskyi/asusrouter) by the `Sync README from asusrouter`
  workflow. Do not edit them here, the next sync overwrites the changes.
  **New supported devices go to `readme/shared/devices.json` in the library repository.**

---

## Pull Requests

- Ensure all prek hooks pass before pushing.
- Make sure your code is covered by tests.
- Describe your changes clearly in the PR description.
- Fill in the pull request template, including the **AI use** part. A bot checks it.

---

## AI use

AI tools are allowed, but their use must be disclosed:

- **Pull requests:** tick whether AI was used, and if so, name the tool and what it did. You should fully understand the code you submit and be able to explain every change. If you do not, leave that box unticked, and the code gets a more detailed review. Do not delete the line.
- **Issues and ideas:** describe only what you see yourself on your device and in your setup. AI-generated analysis, guesses about the code or suggested fixes are not needed: they make reports much harder to work with and often hide the data needed to fix the issue.

---

## Need Help?

If you have any questions or issues, please open an issue on [GitHub](https://github.com/Vaskivskyi/ha-asusrouter/issues).

---

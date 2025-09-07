# todotracker

Scan your repo for `TODO` comments, create/update/close GitHub issues, and optionally
use an AI summarizer (OpenAI or Anthropic) to generate clean titles and bodies.

## Motivation

Developers leave `TODO` comments in code as reminders of work that still needs doing.  
But these often get lost in the noise, forgotten in commits, or never make it to your issue tracker.

**todotracker** bridges that gap:

- It scans your source code for `TODO`s.
- It turns them into GitHub issues automatically.
- It keeps the issues in sync as your code changes.
- It can even polish the issues with AI so they’re clear and actionable.

Your TODOs stop being hidden in code and start living in your workflow.

## Quickstart

```bash
pip install -e .[ai]
export GITHUB_TOKEN=ghp_your_token
export OPENAI_API_KEY=sk-your-key   # or ANTHROPIC_API_KEY

todo-sync scan
todo-sync sync --no-close
```

## Optional config (`.todo-sync.yaml`)

The optional configuration file allows you to **customize how todotracker behaves**. It’s important because it makes the tool adaptable to your team’s workflow instead of forcing one-size-fits-all defaults. Place it at the root of your repository.

```yaml
provider: openai # openai | anthropic | none
model: gpt-4o-mini
label: todo-sync
owners:
  - match: "**/*.ex"
assign: ["midigofrank"]
labels_by_ext:
".ex": ["elixir"]
```

### `provider`

Select which AI service to use for polishing issue titles and bodies:

- `openai` → Uses OpenAI (requires `OPENAI_API_KEY`).
- `anthropic` → Uses Anthropic (requires `ANTHROPIC_API_KEY`).
- `none` → Disables AI (raw TODO text is used).

### `model`

The model to use when AI is enabled. Example: `gpt-4o-mini` for OpenAI or `claude-3-5-haiku-latest` for Anthropic.

### `label`

The default GitHub label applied to all issues. Helps you filter them easily (default is `todo-sync`).

### `owners`

Map file patterns to GitHub usernames for automatic issue assignment. For example:

```yaml
owners:
- match: "**/*.py"
assign: ["backend-dev"]
- match: "frontend/**"
assign: ["frontend-lead"]
```

This ensures the right person gets notified automatically.

### `labels_by_ext`

Add labels based on file extensions, e.g.:

```yaml
labels_by_ext:
".py": ["python"]
".js": ["javascript"]
```

So TODOs in Python files are labeled with `python` in addition to the default label.

## Why is this important?

Without config, todotracker works fine but applies generic defaults. With config, you can:

- Integrate AI seamlessly into your workflow.
- Ensure issues go to the right people (auto-assign owners).
- Tag issues with the right labels for faster triage.
- Keep everything consistent across repos and teams.

## Features

- Multi-language TODO extraction (line + block comments)
- Stable, idempotent IDs so issues aren’t duplicated
- Sync with GitHub: create, update, and close issues
- Local cache `.todo-sync.json` to keep track of synced TODOs
- Optional AI summarization for better titles and bodies
- Auto-assign issues to last committer (`git blame`)
- GitHub Actions workflow support (for CI automation)
- Back-link suggestions (`TODO[#123]`)

## License

Licensed under the [Apache License 2.0](LICENSE).

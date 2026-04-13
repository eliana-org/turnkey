# Contributing to Turnkey

Thanks for considering a contribution. Here's how to get started.

## High-Impact Areas

The biggest ways to help, in priority order:

1. **CRM Adapters** — Follow Up Boss, KVCore, Sierra Interactive, Wise Agent, LionDesk
2. **Pipeline Adapters** — Notion, Asana, ClickUp, Trello, Airtable
3. **Chat Adapters** — Slack, Microsoft Teams, web UI
4. **Email Adapters** — Outlook/Microsoft Graph, IMAP generic
5. **Skills** — State-specific contract forms, regional MLS integrations
6. **Documentation** — Guides, tutorials, video walkthroughs

## Development Setup

```bash
git clone https://github.com/turnkey-ai/turnkey.git
cd turnkey
pip install -e ".[dev]"
```

## Writing an Adapter

Every adapter implements a base class in `turnkey/adapters/{category}/base.py`.

1. Read the base class — every method has docstrings explaining expected behavior
2. Create your adapter file in the same directory (e.g., `turnkey/adapters/crm/followupboss.py`)
3. Implement all abstract methods
4. Add a `ping()` method that tests connectivity
5. Test against a real account (mock tests are welcome too, but real API tests catch real bugs)

### Adapter Checklist

- [ ] All abstract methods implemented
- [ ] `ping()` works
- [ ] Credentials come from config (never hardcoded)
- [ ] Error handling returns clear messages
- [ ] Docstring at module level explaining setup steps
- [ ] Example config snippet in the docstring

## Code Style

- Python 3.11+
- Type hints on all public functions
- `ruff` for formatting and linting
- No external dependencies in core adapters where possible (stdlib preferred)
- Keep it simple — don't add abstractions for hypothetical future needs

## Pull Requests

- Keep PRs focused — one adapter or one feature per PR
- Include a clear description of what changed and why
- Test against real APIs where possible
- Update the README adapter table if adding a new adapter

## Reporting Issues

Open an issue with:
- What you expected to happen
- What actually happened
- Steps to reproduce
- Your config (redact credentials)

## License

By contributing, you agree that your contributions will be licensed under MIT.

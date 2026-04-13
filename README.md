# Turnkey

**An open-source AI operations platform for real estate teams.**

7 AI agents. Your CRM. Your pipeline. Your email. One config file.

---

Turnkey is a multi-agent AI system purpose-built for real estate operations. It coordinates a team of specialized AI agents that handle deal management, lead nurturing, transaction coordination, content creation, and daily intelligence — all integrated with the tools you already use.

This isn't a demo. It was built and battle-tested by a producing real estate agent running live deals, real leads, and real closings. Every line of code survived contact with actual transactions.

## The Problem

Real estate agents juggle a dozen tools that don't talk to each other: CRM, transaction management, email, calendar, MLS, marketing, showing coordination, contracts. Each has its own workflow, its own data silo, its own notification stream. The industry's answer is "hire a $4,000/month assistant" or "buy another SaaS subscription."

Meanwhile, AI can do 80% of that coordination work — if someone wires it up properly.

## The Solution

Turnkey replaces the patchwork with a unified AI operations layer:

- **7 specialized agents** that divide labor the way a real team would
- **Adapter-based integrations** — plug in whatever CRM, pipeline tool, and email client you already use
- **An intelligence layer** that scores every deal's friction, identifies what's stuck, and delegates work automatically
- **A skill system** for domain-specific workflows (CMAs, contracts, listing coordination, lead nurturing)
- **Production-grade infrastructure** — circuit breakers, event bus, checkpoint-resume, nightly state saves

```
You: "What's the status on the Henderson deal?"

Chief of Staff: The Henderson deal (123 Oak St) is in Inspection phase.
  Friction score: 7/10 — inspection deadline is tomorrow and we haven't
  received the report. I've flagged this to Transaction Engine.

Transaction Engine: Inspection report still pending from Atlas Home
  Inspections. I've drafted a follow-up email to the inspector and
  created a task to check for the report by 3 PM. If we don't have
  it by then, I'll escalate to you directly.
```

## Architecture

```
                          +------------------+
                          |   Chat Interface |
                          |  (Discord/Slack) |
                          +--------+---------+
                                   |
                          +--------v---------+
                          |  Agent Router    |
                          |  Chief of Staff  |
                          +--------+---------+
                                   |
              +--------------------+--------------------+
              |          |         |         |          |
        +-----v--+ +----v---+ +--v----+ +--v-----+ +-v--------+
        |Transaction| |Growth | |Analyst| |Content | |Operations|
        |Engine    | |Engine | |       | |Creator | |          |
        +-----+----+ +---+---+ +--+---+ +---+----+ +----+-----+
              |           |        |         |           |
              +-----+-----+--------+---------+-----------+
                    |
           +--------v--------+
           | Adapter Layer   |
           +-+---+---+---+--+
             |   |   |   |
           +-v-+-v-+-v-+-v-+
           |CRM|PM |Email|Cal|
           +---+---+-----+--+
            Lofty Monday Gmail Google
            FUB   Notion Outlook ...
            KVCore Asana
```

## The Agents

| Agent | Role | What It Handles |
|-------|------|-----------------|
| **Chief of Staff** | Orchestrator | Routes work across agents, runs daily intelligence passes, manages memory and context, escalates friction |
| **Transaction Engine** | Deal executor | Contracts, deadlines, inspection/appraisal coordination, closing checklists, deal channel management |
| **Growth Engine** | Lead conversion | Lead nurturing cadences, sphere of influence (33 Touch), follow-up sequences, ad campaign strategy |
| **Analyst** | Research & strategy | Comparative market analysis (CMA), pricing strategy, market research, deal evaluation |
| **Content Creator** | Marketing | MLS descriptions, social media content, video strategy, virtual staging, listing presentations |
| **Operations** | Back office | Property management coordination, vendor management, maintenance tracking |
| **Developer** | Technical | Prompt engineering, integration debugging, automation development |

Every agent has its own workspace, its own memory, and its own skill set. They communicate through the event bus and can delegate work to each other.

## Quick Start

### Prerequisites

- Python 3.11+
- A Discord bot token ([create one here](https://discord.com/developers/applications))
- API credentials for your CRM and pipeline tool

### 1. Clone and install

```bash
git clone https://github.com/turnkey-ai/turnkey.git
cd turnkey
pip install -e .
```

### 2. Configure

```bash
cp turnkey.example.yaml turnkey.yaml
```

Edit `turnkey.yaml` with your credentials and preferences:

```yaml
# turnkey.yaml — minimal setup
llm:
  provider: openai           # openai, anthropic, google, openrouter, ollama
  model: gpt-4o              # any model your provider supports
  api_key: ${OPENAI_API_KEY} # or set the env var directly

chat:
  platform: discord
  token: ${DISCORD_BOT_TOKEN}
  guild_id: "your-guild-id"

adapters:
  crm:
    provider: lofty           # lofty, followupboss, kvcore, sierra
    api_key: ${LOFTY_API_KEY}

  pipeline:
    provider: monday          # monday, notion, asana
    api_token: ${MONDAY_API_TOKEN}
    board_id: "your-board-id"

  email:
    provider: gmail           # gmail, outlook
    credentials_path: ./credentials/gmail_oauth.json
```

### 3. Initialize the database

```bash
turnkey init
```

### 4. Run

```bash
turnkey start
```

That's it. Your Chief of Staff agent is now listening in Discord.

### Solo Agent Mode

Don't need all 7 agents? Start with just the Chief of Staff:

```bash
turnkey start --agents chief_of_staff
```

Add agents as your operation grows:

```bash
turnkey start --agents chief_of_staff,transaction,growth
```

## Adapters

Turnkey doesn't care what CRM you use. Every external integration goes through an adapter interface — a Python class with a standard set of methods. Swap your CRM by changing one line in your config.

### Built-in Adapters

| Category | Provider | Status | Notes |
|----------|----------|--------|-------|
| **CRM** | Lofty (fka Chime) | Full | 75 API endpoints, dual auth (official + legacy) |
| **CRM** | Follow Up Boss | Stub | Interface defined, community welcome |
| **CRM** | KVCore | Stub | Interface defined, community welcome |
| **Pipeline** | Monday.com | Full | Deal CRUD, templates, subitems, deadline tracking |
| **Pipeline** | Notion | Stub | Interface defined, community welcome |
| **Email** | Gmail | Full | OAuth2, deal matching, draft-only safety default |
| **Calendar** | Google Calendar | Full | Event creation, availability, reminders |
| **Chat** | Discord | Full | Multi-channel routing, embeds, file attachments |
| **Chat** | Slack | Stub | Interface defined, community welcome |

### Writing Your Own Adapter

Every adapter implements a base class. Here's the CRM interface:

```python
from turnkey.adapters.crm.base import CRMAdapter

class MyCRMAdapter(CRMAdapter):
    def get_lead(self, lead_id: str) -> Lead:
        """Fetch a single lead by ID."""
        ...

    def search_leads(self, query: str, **filters) -> list[Lead]:
        """Search leads by name, email, phone, or address."""
        ...

    def create_lead(self, data: LeadCreate) -> str:
        """Create a new lead. Returns the new lead ID."""
        ...

    def set_stage(self, lead_id: str, stage: str) -> None:
        """Move a lead to a pipeline stage by name."""
        ...

    def add_note(self, lead_id: str, content: str) -> None:
        """Attach a note to a lead."""
        ...
```

See [docs/adapters.md](docs/adapters.md) for the full interface reference and a step-by-step guide to building adapters for your CRM.

## Intelligence Layer

The intelligence layer is what makes Turnkey more than a chatbot. It runs scheduled passes throughout the day, scoring every active deal on a 10-point friction scale and delegating work automatically.

### How It Works

1. **Data collection** — Pulls deal state from your pipeline, CRM, and local tracking database
2. **Friction scoring** — Scores each deal 1-10 based on: deadline proximity, days stagnant, overdue tasks, communication gaps, missing contacts, blockers
3. **Delegation** — Routes high-friction items to the right agent with full context
4. **Reporting** — Posts summaries to your chat with color-coded friction indicators

### Daily Passes

| Pass | Default Time | Purpose |
|------|-------------|---------|
| **Morning** | 7:30 AM | Full deal sweep, today's priorities, delegation assignments |
| **Midday** | 1:00 PM | Check progress on morning delegations, new friction detection |
| **End of Day** | 4:45 PM | Day summary, rolling items, KPI snapshot |
| **Weekly** | Friday 4:00 PM | Week recap, pipeline health, trend analysis |

### Friction Scoring

```
Score 1-3:  Green  — On track, no action needed
Score 4-6:  Yellow — Attention needed, minor blockers
Score 7-8:  Orange — Significant friction, agent delegation triggered
Score 9-10: Red    — Critical, immediate escalation to human
```

Scoring factors are configurable in `turnkey.yaml`:

```yaml
intelligence:
  passes: [morning, midday, eod, weekly]
  scoring:
    deadline_weight: 2.0        # How much upcoming deadlines affect score
    stagnation_weight: 1.5      # Days without activity
    overdue_task_weight: 2.0    # Incomplete past-due tasks
    communication_gap_weight: 1.0
    missing_contacts_weight: 0.5
  escalation_threshold: 8       # Score at which humans get pinged
```

## Skills

Skills are domain-specific workflows that agents can invoke. Each skill is a markdown file (`SKILL.md`) that defines the agent's instructions, required inputs, and expected outputs.

### Built-in Skills

| Skill | Agent | Purpose |
|-------|-------|---------|
| **CMA** | Analyst | Comparative Market Analysis — hard gate on 9 subject property fields, structured comp evaluation |
| **Contracts** | Transaction | PDF form filling for 28 standard real estate forms (Florida Realtors). 3,364 mapped fields |
| **Lead Intake** | Growth | Quick lead capture with 3D classification (type, source, stage) |
| **Listing Coordinator** | Transaction | Full listing workflow from MLS setup through closing |
| **Showing Feedback** | Transaction | ShowingTime integration, feedback parsing, follow-up automation |
| **Buyer Workflow** | Growth | 5-step buyer pipeline: pre-approval through closing |
| **Seller Workflow** | Growth | Seller lifecycle: qualification through listing agreement |
| **Follow-up** | Growth | Cadence-based lead nurturing (KW, Tom Ferry, Buffini research-backed) |
| **Content Package** | Content Creator | Listing descriptions, social posts, video strategy in one output |

### Custom Skills

Drop a `SKILL.md` file in the `skills/` directory and it's automatically available:

```markdown
# My Custom Skill

## Trigger
When the user asks to "run my custom workflow" or "do the thing"

## Instructions
1. Pull the lead from CRM
2. Check their last communication date
3. Draft a follow-up email using the [warm] tone

## Required Inputs
- Lead ID or name

## Output
- Draft email (never send directly)
- Updated CRM note
```

## Transaction Lifecycle

Turnkey models real estate deals as a 9-stage lifecycle. Each stage has defined entry criteria, required tasks, and exit conditions:

```
Listing → Marketing → Showings → Offer → Contract → Inspection → Appraisal → Closing → Post-Close
```

When a deal is activated, Turnkey:
1. Creates the deal in your pipeline tool with stage-appropriate task templates
2. Opens a dedicated chat channel for the deal
3. Creates a `_workflow.md` file tracking all tasks and state
4. Begins monitoring deadlines and scoring friction
5. Syncs task completion bidirectionally between your pipeline tool and local state

Task templates are included for buyer deals (39 tasks), seller deals (33 tasks), and rental transactions (20 tasks).

## Configuration Reference

See [turnkey.example.yaml](turnkey.example.yaml) for a fully commented configuration file. Key sections:

| Section | Purpose |
|---------|---------|
| `llm` | LLM provider, model, API key, fallbacks |
| `chat` | Chat platform config (Discord/Slack) |
| `adapters` | CRM, pipeline, email, calendar provider configs |
| `agents` | Which agents to run, per-agent model overrides |
| `intelligence` | Pass schedule, scoring weights, thresholds |
| `database` | SQLite paths and settings |
| `skills` | Skill directory paths, enabled/disabled skills |

## Deployment

### Local

```bash
pip install -e .
turnkey start
```

### Docker

```bash
docker compose up -d
```

### VPS / Cloud

See [docs/deployment.md](docs/deployment.md) for production deployment guides covering:
- Systemd service setup
- Nginx reverse proxy for webhooks
- SSL with Let's Encrypt
- Tailscale for private networking
- Nightly backup cron

## Project Structure

```
turnkey/
├── turnkey/                    # Core Python package
│   ├── config.py               # YAML config loader
│   ├── engine.py               # Agent lifecycle and routing
│   ├── database.py             # SQLite schema init and migrations
│   ├── event_bus.py            # JSONL event bus for cross-agent coordination
│   ├── resilience.py           # Circuit breaker, retry with backoff
│   ├── cli.py                  # CLI entry point
│   ├── adapters/               # Integration layer
│   │   ├── crm/                # CRM adapters (Lofty, FUB, KVCore)
│   │   ├── pipeline/           # Pipeline adapters (Monday, Notion)
│   │   ├── email/              # Email adapters (Gmail, Outlook)
│   │   ├── calendar/           # Calendar adapters (Google Calendar)
│   │   └── chat/               # Chat adapters (Discord, Slack)
│   ├── intelligence/           # Intelligence layer
│   │   ├── engine.py           # Pass orchestration
│   │   ├── scoring.py          # Friction scoring algorithm
│   │   └── passes.py           # Morning/midday/EOD/weekly passes
│   ├── deals/                  # Deal lifecycle management
│   │   ├── lifecycle.py        # 9-stage state machine
│   │   ├── tools.py            # Deal CRUD operations
│   │   └── sync.py             # Bidirectional pipeline sync
│   └── skills/                 # Skill loader and built-ins
├── agents/                     # Agent YAML configs
├── scripts/                    # Cron-ready operations scripts
├── docs/                       # Documentation
└── examples/                   # Example configs for different setups
```

## Contributing

Turnkey is open source and contributions are welcome. The highest-impact areas:

1. **New CRM adapters** — Follow Up Boss, KVCore, Sierra Interactive, Wise Agent
2. **New pipeline adapters** — Notion, Asana, ClickUp, Trello
3. **New chat adapters** — Slack, Microsoft Teams
4. **Skills** — Market-specific contract forms, regional MLS integrations
5. **Documentation** — Guides, tutorials, video walkthroughs

See [CONTRIBUTING.md](CONTRIBUTING.md) for development setup and PR guidelines.

## FAQ

**Is this only for real estate?**
The adapter pattern and agent orchestration are domain-agnostic. But the built-in skills, transaction lifecycle, and intelligence scoring are purpose-built for real estate. Fork it and adapt the skills for your industry — the core engine doesn't change.

**What LLM should I use?**
Turnkey is provider-agnostic. It works with OpenAI, Anthropic, Google, OpenRouter, or any OpenAI-compatible API (including local models via Ollama). Use whatever model fits your budget and quality needs. The config supports primary + fallback models.

**Will this send emails on my behalf?**
No. Turnkey enforces a **draft-only policy** by default. Email adapters create drafts — never send directly. This is a deliberate safety design. You review and send.

**How much does it cost to run?**
The software is free. Your costs are LLM API usage (varies by provider and volume — typically $30-100/month for an active agent) plus any CRM/tool API costs. Self-hosting on a $10/month VPS works fine.

**Can I run this without Discord?**
Yes. The chat adapter is pluggable. You can build a Slack adapter, a web UI adapter, or run in headless mode where agents are triggered only by crons and webhooks.

## License

MIT License. See [LICENSE](LICENSE).

---

Built by a real estate agent who believed AI should work *for* agents, not replace them.

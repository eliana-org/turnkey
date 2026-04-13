# Turnkey

**A one-click OpenClaw setup for real estate operations.**

7 AI agents. Your CRM. Your pipeline. Your email. One command.

---

Turnkey is a complete, ready-to-deploy [OpenClaw](https://github.com/openclaw) configuration that turns a bare VPS into a fully operational AI-powered real estate team. It includes agent configurations, skills, integration adapters, an intelligence layer, and operations scripts — everything you need to run a multi-agent real estate operation.

This isn't a demo. It was built and battle-tested by a producing real estate agent running live deals, real leads, and real closings. Every line survived contact with actual transactions.

## What is OpenClaw?

OpenClaw is a multi-agent AI platform that runs specialized agents via Discord (or other chat interfaces). It handles:

- Agent lifecycle management and session routing
- Multi-model LLM provider support (OpenAI, Anthropic, Google, OpenRouter, local models)
- Discord gateway with per-agent channel routing
- Skill loading from SKILL.md files
- Workspace and memory management per agent
- Subagent spawning and delegation
- Exec approvals and security controls

**Turnkey is the real estate configuration layer on top of OpenClaw.** It provides the agents, skills, integrations, and automation that make OpenClaw into a real estate operations platform.

## What You Get

```
┌─────────────────────────────────────────────────────────────────────┐
│                         TURNKEY SETUP                               │
│                                                                     │
│  ┌──────────┐  ┌──────────────────────────────────────────────────┐ │
│  │ OpenClaw │  │              Turnkey Layer                       │ │
│  │ Gateway  │  │                                                  │ │
│  │          │  │  7 Agent Configs    31 Skills    Intelligence    │ │
│  │ • Discord│  │  SOUL.md files      SKILL.md    Friction Score  │ │
│  │ • LLM    │  │  Workspaces         CMA         Daily Passes    │ │
│  │ • Router │  │  Channel routing    Contracts   Delegation      │ │
│  │ • Sessions│ │                     Workflows   Event Bus       │ │
│  │          │  │  Adapters           Scripts     Databases       │ │
│  │          │  │  • Lofty CRM        • Nightly   • Deal cache    │ │
│  │          │  │  • Monday.com       • Intel     • Tracking      │ │
│  │          │  │  • Gmail            • Maint     • Email state   │ │
│  │          │  │  • Google Cal       • EOD       • Event bus     │ │
│  └──────────┘  └──────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────┘
```

## Quick Start

### Prerequisites

- A Linux VPS (Ubuntu 22.04+ recommended, $10-20/month)
- Node.js 20+ and Python 3.11+
- A Discord bot token ([create one here](https://discord.com/developers/applications))
- API credentials for your CRM and pipeline tool

### One-Command Setup

```bash
git clone https://github.com/eliana-org/turnkey.git
cd turnkey
chmod +x setup.sh
./setup.sh
```

The setup script will:
1. Install OpenClaw globally via npm
2. Create the directory structure OpenClaw expects
3. Deploy agent configs, SOUL.md files, and skills
4. Initialize SQLite databases
5. Install Python dependencies for the operations layer
6. Generate your `openclaw.json` config from your answers
7. Set up systemd services
8. Configure cron jobs for intelligence passes and maintenance
9. Start the gateway

### Manual Setup

If you prefer to set things up step by step:

#### 1. Install OpenClaw

```bash
npm install -g openclaw
```

#### 2. Clone Turnkey

```bash
git clone https://github.com/eliana-org/turnkey.git
cd turnkey
```

#### 3. Configure

```bash
cp openclaw.example.json ~/.openclaw/openclaw.json
```

Edit `~/.openclaw/openclaw.json` with your:
- Discord bot token and guild/channel IDs
- LLM provider API keys (OpenAI, Anthropic, Google, OpenRouter — pick any)
- CRM credentials (Lofty API key, or your CRM's equivalent)
- Pipeline tool token (Monday.com, or your tool's equivalent)

#### 4. Deploy agent files

```bash
# Copy agent configs
cp -r agents/ ~/.openclaw/agents/

# Copy skills
cp -r skills/ ~/.openclaw/skills/

# Copy workspace files (SOUL.md, IDENTITY.md for each agent)
cp -r workspaces/ ~/.openclaw/workspaces/

# Copy operation scripts
cp -r scripts/ ~/.openclaw/scripts/

# Copy Python adapters
cp -r turnkey/ ~/.openclaw/turnkey/
```

#### 5. Initialize databases

```bash
cd ~/.openclaw
python3 -c "from turnkey.database import init_all; init_all('./data')"
```

#### 6. Start

```bash
openclaw gateway run
```

## The Agents

Turnkey configures 7 specialized agents, each with its own SOUL.md (personality and instructions), workspace, skill set, and Discord channel routing:

| Agent | Role | Handles | Key Skills |
|-------|------|---------|------------|
| **Chief of Staff** | Orchestrator | Routes work, intelligence passes, memory management, escalation | All skills |
| **Transaction Engine** | Deal executor | Contracts, deadlines, inspections, closings, deal channels | contracts, listing-coordinator, showing-feedback |
| **Growth Engine** | Lead conversion | Nurturing cadences, sphere of influence, follow-ups, ad strategy | lead-intake, buyer-workflow, seller-workflow, followup |
| **Analyst** | Research | CMAs, market analysis, pricing strategy, deal evaluation | cma |
| **Content Creator** | Marketing | MLS descriptions, social content, video strategy, virtual staging | listing-description, social-content, video-strategy |
| **Operations** | Back office | Property management, vendor coordination, maintenance | — |
| **Developer** | Technical | Prompt engineering, integrations, debugging | — |

## Adapters — Plug In Your Tools

Turnkey ships with full adapter implementations for common real estate tools. Each adapter implements a standard interface, so you can swap providers without changing agent code.

### Built-in Adapters

| Category | Provider | Lines | Status |
|----------|----------|-------|--------|
| **CRM** | Lofty (fka Chime) | 1,700 | Full — 75+ API endpoints, dual auth (official API + legacy session) |
| **Pipeline** | Monday.com | 2,500 | Full — GraphQL, templates, date offsets, contact dedup, holiday-aware |
| **Email** | Gmail | — | Via OpenClaw MCP tool or Maton gateway |
| **Calendar** | Google Calendar | — | Via OpenClaw MCP tool |

### Bring Your Own CRM

Every adapter implements a base class. To connect your CRM:

1. Subclass `CRMAdapter` from `turnkey/adapters/crm/base.py`
2. Implement the standard methods (`get_lead`, `search_leads`, `set_stage`, etc.)
3. Drop it in `turnkey/adapters/crm/`
4. Update your `openclaw.json` to point to it

```python
from turnkey.adapters.crm.base import CRMAdapter, Lead, LeadCreate

class FollowUpBossAdapter(CRMAdapter):
    """Follow Up Boss CRM adapter."""

    def get_lead(self, lead_id: str) -> Lead:
        # Your FUB API call here
        ...

    def search_leads(self, query: str, **filters) -> list[Lead]:
        ...

    def set_stage(self, lead_id: str, stage: str) -> None:
        ...
```

Adapters the community could build:
- **CRM:** Follow Up Boss, KVCore, Sierra Interactive, Wise Agent, LionDesk
- **Pipeline:** Notion, Asana, ClickUp, Trello, Airtable
- **Chat:** Slack, Microsoft Teams

## Intelligence Layer

The intelligence layer is what makes this more than a chatbot. It runs scheduled passes throughout the day, scoring every active deal on a 10-point friction scale and delegating work automatically.

### How It Works

1. **Data collection** — Pulls deal state from your pipeline, CRM, and local tracking database (deterministic, no LLM)
2. **Friction scoring** — Scores each deal 1-10 based on 6 weighted factors
3. **LLM synthesis** — Sends structured data to your configured LLM for analysis and delegation recommendations
4. **Reporting** — Posts formatted embeds to Discord with color-coded friction indicators
5. **Event emission** — Writes to the event bus so other agents can react

### Daily Passes

| Pass | Default Time | Purpose |
|------|-------------|---------|
| **Morning** | 7:30 AM | Full deal sweep, today's priorities, delegation assignments |
| **Midday** | 1:00 PM | Progress check on morning delegations, new friction detection |
| **End of Day** | 4:45 PM | Day summary, rolling items, KPI snapshot |
| **Weekly** | Friday 4:00 PM | Week recap, pipeline health, trend analysis |

### Friction Scoring

Deterministic — no LLM involved. Same inputs always produce the same score.

```
Score 1-3:  Green  — On track
Score 4-6:  Yellow — Attention needed
Score 7-8:  Orange — Significant friction, auto-delegation triggered
Score 9-10: Red    — Critical, human escalation
```

| Factor | Weight | What It Measures |
|--------|--------|-----------------|
| Deadline proximity | 2.0 | Days until nearest deadline |
| Blockers | 2.0 | Known blockers on the deal |
| Stagnation | 1.5 | Days since any activity |
| Overdue tasks | 2.0 | Tasks past their due date |
| Communication gap | 1.0 | Days since last communication |
| Missing data | 0.5 | Empty required fields or contacts |

## Skills (31 Included)

Skills are SKILL.md files that OpenClaw loads into agent context when triggered. Turnkey ships with 31 production skills:

| Skill | Agent | Purpose |
|-------|-------|---------|
| **cma** | Analyst | Comparative Market Analysis — hard gate on 9 subject fields |
| **contracts** | Transaction | PDF form filling for 28 real estate forms, 3,364 mapped fields |
| **buyer-workflow** | Growth | 5-step buyer pipeline: pre-approval through closing |
| **seller-workflow** | Growth | Seller lifecycle: qualification through listing agreement |
| **lead-intake** | Growth | Quick lead capture with 3D classification |
| **listing-coordinator** | Transaction | Full listing workflow: MLS to closing |
| **listing-description** | Content Creator | 4 MLS description variants, Fair Housing compliant |
| **showing-feedback** | Transaction | ShowingTime integration, feedback parsing |
| **followup** | Growth | Research-backed nurturing cadences |
| **paid-ads** | Growth | Google + Meta ad campaigns, 5-layer persuasion |
| **social-content** | Content Creator | IG/FB/TikTok content strategy |
| **video-strategy** | Content Creator | Video production strategy and scripts |
| **virtual-staging** | Content Creator | AI room staging via Gemini API |
| **deal-contacts** | Transaction | Audit and fill missing contacts across 7 roles |
| **calling** | Growth | Voice dialer integration (Retell AI) |
| **gmail** | Chief of Staff | Email search and draft creation |
| **memory** | Chief of Staff | Memory audit, search, prune, graph |
| **today** | Chief of Staff | Daily schedule and calendar aggregation |
| **task-done** | Transaction | Mark deal tasks as complete |
| ... | | *+ 12 more* |

### Custom Skills

Drop a SKILL.md file in the skills directory and it's automatically available:

```markdown
# My Custom Skill

## Trigger
When the user asks to "do my custom thing"

## Instructions
1. Pull the lead from CRM
2. Check their last communication
3. Draft a follow-up email

## Required Inputs
- Lead ID or name
```

## Transaction Lifecycle

Turnkey models deals as a 9-stage lifecycle with task templates:

```
Listing → Marketing → Showings → Offer → Contract → Inspection → Appraisal → Closing → Post-Close
```

When a deal is activated:
1. Creates the deal in your pipeline tool with stage-appropriate tasks
2. Opens a dedicated Discord channel for the deal
3. Creates a `_workflow.md` file tracking all tasks and state
4. Begins monitoring deadlines and scoring friction
5. Syncs task completion bidirectionally with your pipeline tool

**Included task templates:**
- Buyer deals: 39 tasks
- Seller deals: 33 tasks
- Rental transactions: 20 tasks

## Operations Scripts

Cron-ready Python scripts that run alongside the OpenClaw gateway:

| Script | Schedule | Purpose |
|--------|----------|---------|
| `intelligence_pass.py` | 4x daily | Run morning/midday/eod/weekly intelligence passes |
| `nightly_save.py` | 11:55 PM | Regenerate workflows, mark stale items, rotate event bus |
| `maintenance.py` | 8:00 AM | Health check: databases, disk, services, API health |
| `deal_task_sync.py` | Hourly | Bidirectional sync: SQLite tasks <-> pipeline subitems |
| `eod_report.py` | 4:45 PM | End-of-day consolidated report to Discord |
| `roster_refresh.py` | Hourly | Refresh deal/contact cache from CRM + pipeline |

## OpenClaw Configuration

Turnkey generates an `openclaw.json` that configures the full platform:

```jsonc
{
  "agents": {
    "defaults": {
      "model": {
        "primary": "openai-codex/gpt-5.4",       // Your primary LLM
        "fallbacks": ["google/gemini-3.1-pro"]     // Fallback providers
      },
      "models": {                                  // Model aliases for /model switching
        "openai/gpt-4o": { "alias": "gpt4o" },
        "anthropic/claude-opus-4-6": { "alias": "opus" }
        // Add any model your provider supports
      }
    },
    "list": [
      {
        "id": "eliana",                            // Your Chief of Staff
        "default": true,
        "name": "Chief of Staff",
        "model": "openai-codex/gpt-5.4",
        "workspace": "~/.openclaw/workspace",
        "subagents": {
          "allowAgents": ["analyst", "transaction", "growth", "content-creator", "operations", "developer"]
        }
      }
      // ... 6 more agents
    ]
  },
  "discord": {
    "token": "your-bot-token",
    "guildId": "your-guild-id",
    "channels": { /* per-agent channel routing */ }
  },
  "plugins": {
    "discord": { "enabled": true },
    "openai": { "enabled": true },
    "anthropic": { "enabled": true },
    "google": { "enabled": true },
    "openrouter": { "enabled": true }
  }
}
```

## Project Structure

```
turnkey/
├── setup.sh                        # One-command installer
├── openclaw.example.json            # OpenClaw gateway config template
│
├── agents/                          # Agent configurations
│   ├── chief_of_staff.yaml          #   Each agent's role, skills, delegation rules
│   ├── transaction.yaml
│   ├── growth.yaml
│   ├── analyst.yaml
│   ├── content_creator.yaml
│   ├── operations.yaml
│   └── developer.yaml
│
├── workspaces/                      # Agent SOUL.md and IDENTITY.md files
│   ├── chief_of_staff/SOUL.md       #   Personality, instructions, context
│   ├── transaction/SOUL.md
│   └── ...
│
├── skills/                          # SKILL.md files (31 included)
│   ├── cma/SKILL.md
│   ├── contracts/SKILL.md
│   ├── lead-intake/SKILL.md
│   └── ...
│
├── turnkey/                         # Python operations layer
│   ├── adapters/                    #   CRM, pipeline, email, calendar, chat
│   │   ├── crm/lofty.py            #     Full Lofty implementation
│   │   ├── pipeline/monday.py       #     Full Monday.com implementation
│   │   └── */base.py               #     Adapter interfaces for your own
│   ├── intelligence/                #   Friction scoring + daily passes
│   │   ├── scoring.py
│   │   └── engine.py
│   ├── deals/lifecycle.py           #   9-stage deal state machine
│   ├── database.py                  #   SQLite schemas
│   ├── event_bus.py                 #   Cross-agent JSONL event coordination
│   └── resilience.py                #   Circuit breaker + retry
│
├── scripts/                         # Cron-ready operations scripts
│   ├── intelligence_pass.py
│   ├── nightly_save.py
│   ├── maintenance.py
│   └── ...
│
├── docs/                            # Documentation
│   ├── architecture.md
│   ├── adapters.md
│   └── deployment.md
│
└── examples/
    ├── solo-agent/                  # Minimal: 1 agent, 1 CRM
    └── full-team/                   # Full 7-agent production setup
```

## Deployment Options

### VPS (Recommended)

A $10/month VPS runs the full 7-agent setup. See [docs/deployment.md](docs/deployment.md) for:
- Systemd service setup
- Cron job configuration
- Nginx reverse proxy for webhooks
- Tailscale private networking
- Nightly backup scripts

### Docker

```bash
docker compose up -d
```

### Local Development

```bash
npm install -g openclaw
pip install -e .
openclaw gateway run
```

## Cost to Run

| Component | Cost |
|-----------|------|
| VPS (2 CPU, 2GB RAM) | $10-20/mo |
| LLM API usage | $30-100/mo |
| CRM subscription | Your existing plan |
| Pipeline tool | Your existing plan |
| Discord | Free |
| **Total** | **$40-120/mo** |

Compare to a human transaction coordinator at $3,000-5,000/month.

## Contributing

Contributions welcome. Highest-impact areas:

1. **CRM adapters** — Follow Up Boss, KVCore, Sierra, Wise Agent, LionDesk
2. **Pipeline adapters** — Notion, Asana, ClickUp, Trello
3. **Chat adapters** — Slack, Microsoft Teams
4. **Skills** — State-specific contract forms, regional MLS integrations
5. **Documentation** — Setup guides, video walkthroughs

See [CONTRIBUTING.md](CONTRIBUTING.md) for details.

## FAQ

**What is OpenClaw?**
OpenClaw is the multi-agent AI platform that Turnkey runs on. It handles the gateway (Discord bot), agent routing, LLM provider management, session handling, and skill loading. Turnkey provides the real estate configuration, skills, and operations layer.

**Is this only for real estate?**
The OpenClaw platform is domain-agnostic. Turnkey is the real estate layer — the skills, lifecycle, adapters, and intelligence scoring are purpose-built for real estate. Fork it and swap the skills/adapters for your industry.

**What LLM should I use?**
OpenClaw is provider-agnostic. It works with OpenAI, Anthropic, Google, OpenRouter, or any compatible API. Configure primary + fallback models in `openclaw.json`. Use whatever fits your budget and quality needs.

**Will this send emails on my behalf?**
No. The email adapter enforces a **draft-only policy** by default. Agents create drafts — never send directly. This is a deliberate safety design.

**Can I run fewer than 7 agents?**
Yes. Configure only the agents you need in `openclaw.json`. Start with just the Chief of Staff and add agents as your operation grows.

**Can I use this without Discord?**
OpenClaw supports multiple chat interfaces. Discord is the default and most tested. Community Slack and web UI adapters are welcome.

## License

MIT — See [LICENSE](LICENSE).

---

Built on [OpenClaw](https://github.com/openclaw). Built by a real estate agent who believed AI should work *for* agents, not replace them.

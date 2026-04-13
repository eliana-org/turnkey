"""YAML configuration loader with environment variable interpolation."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


_ENV_PATTERN = re.compile(r"\$\{([^}]+)\}")


def _interpolate_env(value: str) -> str:
    """Replace ${VAR_NAME} with environment variable values."""
    def replacer(match: re.Match) -> str:
        var = match.group(1)
        env_val = os.environ.get(var)
        if env_val is None:
            raise ValueError(f"Environment variable {var} is not set")
        return env_val
    return _ENV_PATTERN.sub(replacer, value)


def _deep_interpolate(obj: Any) -> Any:
    """Recursively interpolate environment variables in config values."""
    if isinstance(obj, str):
        return _interpolate_env(obj)
    if isinstance(obj, dict):
        return {k: _deep_interpolate(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_deep_interpolate(v) for v in obj]
    return obj


@dataclass
class LLMConfig:
    provider: str = "openai"
    model: str = "gpt-4o"
    api_key: str = ""
    base_url: str | None = None
    fallbacks: list[dict[str, str]] = field(default_factory=list)
    max_tokens: int = 4096
    temperature: float = 0.7


@dataclass
class ChatConfig:
    platform: str = "discord"
    token: str = ""
    guild_id: str = ""
    channels: dict[str, str] = field(default_factory=dict)


@dataclass
class AdapterConfig:
    provider: str = ""
    config: dict[str, Any] = field(default_factory=dict)


@dataclass
class IntelligenceConfig:
    enabled: bool = True
    passes: list[str] = field(default_factory=lambda: ["morning", "midday", "eod", "weekly"])
    scoring: dict[str, float] = field(default_factory=lambda: {
        "deadline_weight": 2.0,
        "stagnation_weight": 1.5,
        "overdue_task_weight": 2.0,
        "communication_gap_weight": 1.0,
        "missing_contacts_weight": 0.5,
    })
    escalation_threshold: int = 8
    schedule: dict[str, str] = field(default_factory=lambda: {
        "morning": "07:30",
        "midday": "13:00",
        "eod": "16:45",
        "weekly": "fri:16:00",
    })


@dataclass
class DatabaseConfig:
    path: str = "./data/turnkey.db"
    tracking_path: str = "./data/tracking.db"


@dataclass
class AgentDef:
    id: str = ""
    name: str = ""
    role: str = ""
    model: str | None = None
    workspace: str = ""
    skills: list[str] = field(default_factory=list)
    can_delegate_to: list[str] = field(default_factory=list)


@dataclass
class TurnkeyConfig:
    llm: LLMConfig = field(default_factory=LLMConfig)
    chat: ChatConfig = field(default_factory=ChatConfig)
    adapters: dict[str, AdapterConfig] = field(default_factory=dict)
    intelligence: IntelligenceConfig = field(default_factory=IntelligenceConfig)
    database: DatabaseConfig = field(default_factory=DatabaseConfig)
    agents: list[AgentDef] = field(default_factory=list)
    skills_dir: str = "./skills"
    workspace_dir: str = "./workspaces"
    log_dir: str = "./logs"


def load_config(path: str | Path = "turnkey.yaml") -> TurnkeyConfig:
    """Load and validate a Turnkey configuration file.

    Supports ${ENV_VAR} interpolation for secrets.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")

    with open(path) as f:
        raw = yaml.safe_load(f)

    if not raw:
        raise ValueError(f"Config file is empty: {path}")

    raw = _deep_interpolate(raw)

    config = TurnkeyConfig()

    # LLM
    if "llm" in raw:
        llm = raw["llm"]
        config.llm = LLMConfig(
            provider=llm.get("provider", "openai"),
            model=llm.get("model", "gpt-4o"),
            api_key=llm.get("api_key", ""),
            base_url=llm.get("base_url"),
            fallbacks=llm.get("fallbacks", []),
            max_tokens=llm.get("max_tokens", 4096),
            temperature=llm.get("temperature", 0.7),
        )

    # Chat
    if "chat" in raw:
        chat = raw["chat"]
        config.chat = ChatConfig(
            platform=chat.get("platform", "discord"),
            token=chat.get("token", ""),
            guild_id=str(chat.get("guild_id", "")),
            channels=chat.get("channels", {}),
        )

    # Adapters
    if "adapters" in raw:
        for name, adapter_raw in raw["adapters"].items():
            provider = adapter_raw.pop("provider", "")
            config.adapters[name] = AdapterConfig(provider=provider, config=adapter_raw)

    # Intelligence
    if "intelligence" in raw:
        intel = raw["intelligence"]
        config.intelligence = IntelligenceConfig(
            enabled=intel.get("enabled", True),
            passes=intel.get("passes", ["morning", "midday", "eod", "weekly"]),
            scoring=intel.get("scoring", config.intelligence.scoring),
            escalation_threshold=intel.get("escalation_threshold", 8),
            schedule=intel.get("schedule", config.intelligence.schedule),
        )

    # Database
    if "database" in raw:
        db = raw["database"]
        config.database = DatabaseConfig(
            path=db.get("path", "./data/turnkey.db"),
            tracking_path=db.get("tracking_path", "./data/tracking.db"),
        )

    # Agents
    if "agents" in raw:
        for agent_raw in raw["agents"]:
            config.agents.append(AgentDef(
                id=agent_raw.get("id", ""),
                name=agent_raw.get("name", ""),
                role=agent_raw.get("role", ""),
                model=agent_raw.get("model"),
                workspace=agent_raw.get("workspace", ""),
                skills=agent_raw.get("skills", []),
                can_delegate_to=agent_raw.get("can_delegate_to", []),
            ))

    # Paths
    config.skills_dir = raw.get("skills_dir", "./skills")
    config.workspace_dir = raw.get("workspace_dir", "./workspaces")
    config.log_dir = raw.get("log_dir", "./logs")

    return config

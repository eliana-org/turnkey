"""Turnkey CLI — entry point for the platform.

Usage:
    turnkey init          Initialize databases and workspace
    turnkey start         Start the platform (all configured agents)
    turnkey start --agents chief_of_staff,transaction
    turnkey intelligence  Run an intelligence pass manually
    turnkey discover-columns  Auto-detect pipeline board column IDs
    turnkey status        Show platform health
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def cmd_init(args: argparse.Namespace) -> None:
    """Initialize databases and workspace directories."""
    from turnkey.config import load_config
    from turnkey.database import init_all

    config_path = args.config or "turnkey.yaml"

    if not Path(config_path).exists():
        print(f"Config file not found: {config_path}")
        print("Run: cp turnkey.example.yaml turnkey.yaml")
        sys.exit(1)

    config = load_config(config_path)

    # Create directories
    for d in [config.workspace_dir, config.log_dir, config.skills_dir, "data", "credentials"]:
        Path(d).mkdir(parents=True, exist_ok=True)

    # Create agent workspaces
    for agent in config.agents:
        workspace = agent.workspace or f"{config.workspace_dir}/{agent.id}"
        Path(workspace).mkdir(parents=True, exist_ok=True)

    # Initialize databases
    main_conn, tracking_conn = init_all(Path(config.database.path).parent)
    main_conn.close()
    tracking_conn.close()

    print("Initialized:")
    print(f"  Databases: {config.database.path}, {config.database.tracking_path}")
    print(f"  Workspaces: {config.workspace_dir}/")
    print(f"  Logs: {config.log_dir}/")
    print(f"  Skills: {config.skills_dir}/")
    print(f"  Agents: {len(config.agents)} configured")


def cmd_start(args: argparse.Namespace) -> None:
    """Start the platform."""
    from turnkey.config import load_config

    config = load_config(args.config or "turnkey.yaml")

    agent_filter = args.agents.split(",") if args.agents else None

    if agent_filter:
        active = [a for a in config.agents if a.id in agent_filter]
        print(f"Starting {len(active)} agent(s): {', '.join(a.name for a in active)}")
    else:
        active = config.agents
        print(f"Starting all {len(active)} agents")

    print(f"Chat: {config.chat.platform}")
    print(f"LLM: {config.llm.provider}/{config.llm.model}")
    print(f"CRM: {config.adapters.get('crm', {})}")
    print()

    # TODO: Initialize adapters, start chat gateway, register message handlers
    print("Platform startup not yet implemented.")
    print("This is the framework — the gateway integration is coming in v0.2.")
    print()
    print("What IS working right now:")
    print("  - Adapter interfaces and implementations (Lofty, Monday.com)")
    print("  - Intelligence engine (friction scoring, delegation)")
    print("  - Deal lifecycle management (9-stage state machine)")
    print("  - Database schemas and initialization")
    print("  - Event bus for cross-agent coordination")
    print()
    print("See the README for architecture details and contribution guide.")


def cmd_intelligence(args: argparse.Namespace) -> None:
    """Run an intelligence pass manually."""
    from turnkey.config import load_config
    from turnkey.intelligence.engine import IntelligenceEngine

    config = load_config(args.config or "turnkey.yaml")
    pass_type = args.pass_type or "morning"

    engine = IntelligenceEngine(
        tracking_db=config.database.tracking_path,
        main_db=config.database.path,
    )

    result = engine.run_pass(pass_type)

    print(f"\n{pass_type.title()} Intelligence Pass Complete")
    print(f"  Active deals: {result['deals']}")
    print(f"  Delegations: {len(result['delegations'])}")
    print(f"\nScores:")
    for score in result["scores"]:
        indicator = {"green": "+", "yellow": "~", "orange": "!", "red": "X"}[score["color"]]
        print(f"  [{indicator}] {score['address'] or score['deal_id']}: {score['score']}/10")

    if result["delegations"]:
        print(f"\nDelegations:")
        for d in result["delegations"]:
            print(f"  {d['address']} -> {d['agent']} ({d['reason']})")


def cmd_status(args: argparse.Namespace) -> None:
    """Show platform health status."""
    from turnkey.config import load_config

    config = load_config(args.config or "turnkey.yaml")

    print("Turnkey Status")
    print(f"  Config: {args.config or 'turnkey.yaml'}")
    print(f"  LLM: {config.llm.provider}/{config.llm.model}")
    print(f"  Chat: {config.chat.platform}")
    print(f"  Agents: {len(config.agents)}")
    print(f"  Adapters: {', '.join(config.adapters.keys())}")
    print(f"  Intelligence: {'enabled' if config.intelligence.enabled else 'disabled'}")

    # Check database
    main_db = Path(config.database.path)
    tracking_db = Path(config.database.tracking_path)
    print(f"  Main DB: {'exists' if main_db.exists() else 'not initialized'}")
    print(f"  Tracking DB: {'exists' if tracking_db.exists() else 'not initialized'}")

    # Check adapters
    for name, adapter_cfg in config.adapters.items():
        print(f"  {name}: {adapter_cfg.provider or 'not configured'}")


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        prog="turnkey",
        description="Turnkey — AI operations platform for real estate teams",
    )
    parser.add_argument("--config", "-c", help="Path to config file (default: turnkey.yaml)")

    sub = parser.add_subparsers(dest="command")

    sub.add_parser("init", help="Initialize databases and workspace")

    start_parser = sub.add_parser("start", help="Start the platform")
    start_parser.add_argument("--agents", "-a", help="Comma-separated agent IDs to start")

    intel_parser = sub.add_parser("intelligence", help="Run an intelligence pass")
    intel_parser.add_argument("pass_type", nargs="?", default="morning",
                              choices=["morning", "midday", "eod", "weekly"])

    sub.add_parser("status", help="Show platform health")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(0)

    commands = {
        "init": cmd_init,
        "start": cmd_start,
        "intelligence": cmd_intelligence,
        "status": cmd_status,
    }

    commands[args.command](args)


if __name__ == "__main__":
    main()

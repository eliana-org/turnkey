#!/usr/bin/env bash
# ============================================================================
# Turnkey Setup — One-command OpenClaw deployment for real estate
# ============================================================================
# This script installs OpenClaw, deploys Turnkey configs, initializes
# databases, and optionally sets up systemd services and cron jobs.
#
# Usage:
#   ./setup.sh              Interactive setup (recommended for first run)
#   ./setup.sh --minimal    Install only, skip service/cron setup
#   ./setup.sh --update     Update an existing installation
# ============================================================================

set -euo pipefail

TURNKEY_DIR="$(cd "$(dirname "$0")" && pwd)"
OPENCLAW_DIR="${HOME}/.openclaw"
DATA_DIR="${OPENCLAW_DIR}/data"
LOG_DIR="${OPENCLAW_DIR}/logs"
CRED_DIR="${OPENCLAW_DIR}/credentials"
PYTHON="python3"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

log()  { echo -e "${GREEN}[turnkey]${NC} $*"; }
warn() { echo -e "${YELLOW}[turnkey]${NC} $*"; }
err()  { echo -e "${RED}[turnkey]${NC} $*" >&2; }
ask()  { echo -en "${BLUE}[turnkey]${NC} $* "; }

# ── Preflight Checks ───────────────────────────────────────────────────

check_prereqs() {
    log "Checking prerequisites..."

    if ! command -v node &>/dev/null; then
        err "Node.js not found. Install Node.js 20+:"
        err "  curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -"
        err "  sudo apt-get install -y nodejs"
        exit 1
    fi

    NODE_VER=$(node -v | sed 's/v//' | cut -d. -f1)
    if [ "$NODE_VER" -lt 20 ]; then
        err "Node.js 20+ required (found: $(node -v))"
        exit 1
    fi

    if ! command -v "$PYTHON" &>/dev/null; then
        err "Python 3 not found. Install Python 3.11+:"
        err "  sudo apt-get install -y python3 python3-pip"
        exit 1
    fi

    if ! command -v npm &>/dev/null; then
        err "npm not found. It should come with Node.js."
        exit 1
    fi

    log "Prerequisites OK (Node $(node -v), Python $($PYTHON --version 2>&1 | cut -d' ' -f2))"
}

# ── Install OpenClaw ────────────────────────────────────────────────────

install_openclaw() {
    if command -v openclaw &>/dev/null; then
        log "OpenClaw already installed ($(openclaw --version 2>/dev/null || echo 'unknown version'))"
        ask "Reinstall/update? [y/N]"
        read -r ans
        if [[ "$ans" != "y" && "$ans" != "Y" ]]; then
            return
        fi
    fi

    log "Installing OpenClaw..."
    npm install -g openclaw
    log "OpenClaw installed: $(openclaw --version 2>/dev/null || echo 'OK')"
}

# ── Create Directory Structure ──────────────────────────────────────────

create_dirs() {
    log "Creating OpenClaw directory structure..."

    mkdir -p "${OPENCLAW_DIR}"/{agents,workspaces,skills,scripts,workspace/memory/topics}
    mkdir -p "${DATA_DIR}"
    mkdir -p "${LOG_DIR}"
    mkdir -p "${CRED_DIR}"

    # Per-agent workspaces
    for agent in chief_of_staff transaction growth analyst content_creator operations developer; do
        mkdir -p "${OPENCLAW_DIR}/workspaces/${agent}"
        mkdir -p "${OPENCLAW_DIR}/agents/${agent}/agent"
        mkdir -p "${OPENCLAW_DIR}/agents/${agent}/sessions"
    done

    log "Directory structure created at ${OPENCLAW_DIR}"
}

# ── Deploy Files ────────────────────────────────────────────────────────

deploy_files() {
    log "Deploying Turnkey files..."

    # Skills
    if [ -d "${TURNKEY_DIR}/skills" ]; then
        cp -r "${TURNKEY_DIR}/skills/"* "${OPENCLAW_DIR}/skills/" 2>/dev/null || true
        SKILL_COUNT=$(find "${OPENCLAW_DIR}/skills" -name "SKILL.md" | wc -l)
        log "  Skills: ${SKILL_COUNT} deployed"
    fi

    # Workspace files (SOUL.md, IDENTITY.md)
    if [ -d "${TURNKEY_DIR}/workspaces" ]; then
        cp -r "${TURNKEY_DIR}/workspaces/"* "${OPENCLAW_DIR}/workspaces/" 2>/dev/null || true
        log "  Workspace files deployed"
    fi

    # Python operations layer
    if [ -d "${TURNKEY_DIR}/turnkey" ]; then
        cp -r "${TURNKEY_DIR}/turnkey" "${OPENCLAW_DIR}/turnkey"
        log "  Python adapters + intelligence layer deployed"
    fi

    # Operations scripts
    if [ -d "${TURNKEY_DIR}/scripts" ]; then
        cp -r "${TURNKEY_DIR}/scripts/"* "${OPENCLAW_DIR}/scripts/" 2>/dev/null || true
        SCRIPT_COUNT=$(find "${OPENCLAW_DIR}/scripts" -name "*.py" | wc -l)
        log "  Scripts: ${SCRIPT_COUNT} deployed"
    fi

    log "Files deployed"
}

# ── Initialize Databases ────────────────────────────────────────────────

init_databases() {
    log "Initializing databases..."

    cd "${OPENCLAW_DIR}"
    $PYTHON -c "
import sys
sys.path.insert(0, '${OPENCLAW_DIR}')
from turnkey.database import init_all
main_conn, tracking_conn = init_all('${DATA_DIR}')
main_conn.close()
tracking_conn.close()
print('Databases initialized')
" 2>/dev/null || {
        # Fallback: manual init
        $PYTHON -c "
import sqlite3, pathlib
pathlib.Path('${DATA_DIR}').mkdir(parents=True, exist_ok=True)
for db in ['turnkey.db', 'tracking.db']:
    conn = sqlite3.connect('${DATA_DIR}/' + db)
    conn.execute('PRAGMA journal_mode=WAL')
    conn.close()
    print(f'  Created {db}')
"
    }

    log "Databases ready at ${DATA_DIR}"
}

# ── Install Python Dependencies ─────────────────────────────────────────

install_python_deps() {
    log "Installing Python dependencies..."

    if [ -f "${TURNKEY_DIR}/pyproject.toml" ]; then
        cd "${TURNKEY_DIR}"
        $PYTHON -m pip install -e . --quiet 2>/dev/null || {
            warn "pip install failed, installing minimal deps..."
            $PYTHON -m pip install pyyaml --quiet 2>/dev/null || true
        }
    fi

    log "Python dependencies installed"
}

# ── Interactive Configuration ───────────────────────────────────────────

configure_interactive() {
    log ""
    log "═══════════════════════════════════════════════════"
    log "  OpenClaw Configuration"
    log "═══════════════════════════════════════════════════"
    log ""

    # Discord
    ask "Discord bot token:"
    read -r DISCORD_TOKEN
    ask "Discord guild (server) ID:"
    read -r GUILD_ID

    # LLM
    log ""
    log "LLM Provider (pick one or more):"
    log "  1. OpenAI (GPT-4o, Codex)"
    log "  2. Anthropic (Claude)"
    log "  3. Google (Gemini)"
    log "  4. OpenRouter (multi-provider)"
    log "  5. Ollama (local)"
    ask "Primary provider [1-5]:"
    read -r LLM_CHOICE

    case "$LLM_CHOICE" in
        1) LLM_PROVIDER="openai"; ask "OpenAI API key:"; read -r LLM_KEY ;;
        2) LLM_PROVIDER="anthropic"; ask "Anthropic API key:"; read -r LLM_KEY ;;
        3) LLM_PROVIDER="google"; ask "Google API key:"; read -r LLM_KEY ;;
        4) LLM_PROVIDER="openrouter"; ask "OpenRouter API key:"; read -r LLM_KEY ;;
        5) LLM_PROVIDER="ollama"; LLM_KEY="" ;;
        *) LLM_PROVIDER="openai"; ask "OpenAI API key:"; read -r LLM_KEY ;;
    esac

    # CRM
    log ""
    log "CRM Provider:"
    log "  1. Lofty (fka Chime)"
    log "  2. Follow Up Boss"
    log "  3. Other / Skip"
    ask "CRM [1-3]:"
    read -r CRM_CHOICE

    CRM_KEY=""
    case "$CRM_CHOICE" in
        1) ask "Lofty API key:"; read -r CRM_KEY ;;
        2) ask "Follow Up Boss API key:"; read -r CRM_KEY ;;
    esac

    # Pipeline
    log ""
    log "Pipeline/Transaction Tool:"
    log "  1. Monday.com"
    log "  2. Notion"
    log "  3. Other / Skip"
    ask "Pipeline [1-3]:"
    read -r PIPELINE_CHOICE

    PIPELINE_KEY=""
    case "$PIPELINE_CHOICE" in
        1) ask "Monday.com API token:"; read -r PIPELINE_KEY ;;
        2) ask "Notion API key:"; read -r PIPELINE_KEY ;;
    esac

    # Save credentials
    log ""
    log "Saving credentials..."

    cat > "${CRED_DIR}/config.env" <<ENVEOF
DISCORD_BOT_TOKEN=${DISCORD_TOKEN}
DISCORD_GUILD_ID=${GUILD_ID}
LLM_PROVIDER=${LLM_PROVIDER}
LLM_API_KEY=${LLM_KEY}
CRM_API_KEY=${CRM_KEY}
PIPELINE_API_TOKEN=${PIPELINE_KEY}
ENVEOF

    chmod 600 "${CRED_DIR}/config.env"
    log "Credentials saved to ${CRED_DIR}/config.env"

    # Generate openclaw.json
    log "Generating openclaw.json..."
    if [ -f "${TURNKEY_DIR}/openclaw.example.json" ]; then
        cp "${TURNKEY_DIR}/openclaw.example.json" "${OPENCLAW_DIR}/openclaw.json"
        log "  Copied template — edit ${OPENCLAW_DIR}/openclaw.json with your IDs"
    fi
}

# ── Systemd Services ────────────────────────────────────────────────────

setup_services() {
    ask "Set up systemd service for OpenClaw gateway? [y/N]"
    read -r ans
    if [[ "$ans" != "y" && "$ans" != "Y" ]]; then
        return
    fi

    OPENCLAW_BIN=$(which openclaw 2>/dev/null || echo "/usr/local/bin/openclaw")

    sudo tee /etc/systemd/system/openclaw-gateway.service > /dev/null <<SVCEOF
[Unit]
Description=OpenClaw Gateway (Turnkey)
After=network.target

[Service]
Type=simple
User=$(whoami)
WorkingDirectory=${OPENCLAW_DIR}
ExecStart=${OPENCLAW_BIN} gateway run
Restart=always
RestartSec=10
Environment=PYTHONUNBUFFERED=1
EnvironmentFile=${CRED_DIR}/config.env

[Install]
WantedBy=multi-user.target
SVCEOF

    sudo systemctl daemon-reload
    sudo systemctl enable openclaw-gateway
    log "Systemd service created. Start with: sudo systemctl start openclaw-gateway"
}

# ── Cron Jobs ───────────────────────────────────────────────────────────

setup_crons() {
    ask "Set up cron jobs for intelligence passes and maintenance? [y/N]"
    read -r ans
    if [[ "$ans" != "y" && "$ans" != "Y" ]]; then
        return
    fi

    # Get existing crontab (or empty)
    EXISTING=$(crontab -l 2>/dev/null || echo "")

    CRON_BLOCK="
# === TURNKEY CRONS (auto-generated) ===
# Intelligence passes (adjust UTC offsets for your timezone)
30 11 * * 1-5  cd ${OPENCLAW_DIR} && ${PYTHON} scripts/intelligence_pass.py --morning >> ${LOG_DIR}/intelligence.log 2>&1
0  17 * * 1-5  cd ${OPENCLAW_DIR} && ${PYTHON} scripts/intelligence_pass.py --midday >> ${LOG_DIR}/intelligence.log 2>&1
45 20 * * 1-5  cd ${OPENCLAW_DIR} && ${PYTHON} scripts/intelligence_pass.py --eod >> ${LOG_DIR}/intelligence.log 2>&1
0  20 * * 5    cd ${OPENCLAW_DIR} && ${PYTHON} scripts/intelligence_pass.py --weekly >> ${LOG_DIR}/intelligence.log 2>&1

# Nightly save (end of day)
55 3 * * *     cd ${OPENCLAW_DIR} && ${PYTHON} scripts/nightly_save.py >> ${LOG_DIR}/nightly_save.log 2>&1

# Daily maintenance (morning)
0 12 * * *     cd ${OPENCLAW_DIR} && ${PYTHON} scripts/maintenance.py >> ${LOG_DIR}/maintenance.log 2>&1
# === END TURNKEY CRONS ==="

    echo "${EXISTING}${CRON_BLOCK}" | crontab -
    log "Cron jobs installed. View with: crontab -l"
}

# ── Main ────────────────────────────────────────────────────────────────

main() {
    echo ""
    echo "  ╔══════════════════════════════════════╗"
    echo "  ║         TURNKEY SETUP                ║"
    echo "  ║  OpenClaw for Real Estate            ║"
    echo "  ╚══════════════════════════════════════╝"
    echo ""

    MODE="${1:-interactive}"

    check_prereqs

    case "$MODE" in
        --minimal)
            install_openclaw
            create_dirs
            deploy_files
            init_databases
            install_python_deps
            log ""
            log "Minimal install complete."
            log "Edit ${OPENCLAW_DIR}/openclaw.json, then run: openclaw gateway run"
            ;;
        --update)
            deploy_files
            init_databases
            log ""
            log "Update complete. Restart the gateway to pick up changes."
            ;;
        *)
            install_openclaw
            create_dirs
            deploy_files
            init_databases
            install_python_deps
            configure_interactive
            setup_services
            setup_crons

            log ""
            log "═══════════════════════════════════════════════════"
            log "  Setup Complete!"
            log "═══════════════════════════════════════════════════"
            log ""
            log "  Next steps:"
            log "  1. Edit ${OPENCLAW_DIR}/openclaw.json"
            log "     - Add your Discord channel IDs"
            log "     - Verify LLM and adapter settings"
            log "  2. Start the gateway:"
            log "     sudo systemctl start openclaw-gateway"
            log "     # or: cd ${OPENCLAW_DIR} && openclaw gateway run"
            log "  3. Talk to your Chief of Staff in Discord!"
            log ""
            log "  Docs: https://github.com/eliana-org/turnkey/tree/main/docs"
            log ""
            ;;
    esac
}

main "$@"

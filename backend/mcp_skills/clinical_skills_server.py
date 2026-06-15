"""
LUMEN Clinical Skills — MCP Server
==================================
Exposes the five deterministic, WHO-derived clinical functions as **MCP tools**
(Model Context Protocol) so they can be consumed as *custom skills* by Qwen-Agent
or any MCP-capable client. The functions themselves live in ``tools.py`` and stay
the single source of truth — this server is a thin, safety-preserving adapter.

Every dose, z-score, and ORS volume is computed in code with hard safety caps:
the language model decides *which* skill to call; the skill decides the number.

Run standalone:
    cd backend
    python -m mcp_skills.clinical_skills_server            # stdio (for Qwen-Agent / Claude Desktop)
    python -m mcp_skills.clinical_skills_server --http      # streamable-http on :8765 (for cloud)

Register with Qwen-Agent (stdio) via an mcpServers block:
    {"mcpServers": {"lumen-clinical-skills":
        {"command": "python", "args": ["-m", "mcp_skills.clinical_skills_server"]}}}
"""

import sys
from pathlib import Path

# Allow running as a standalone process: put backend/ on the path so `tools` imports.
_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from mcp.server.fastmcp import FastMCP  # type: ignore

from tools import execute_tool

mcp = FastMCP("lumen-clinical-skills")


@mcp.tool()
def calculate_zscore(weight_kg: float, age_days: int, sex: str) -> dict:
    """Weight-for-age z-score (WHO 2006 LMS). sex: 'male' | 'female'. age_days 0-28.
    Flags underweight / severe underweight. Computed deterministically."""
    return execute_tool("calculate_zscore", {"weight_kg": weight_kg, "age_days": age_days, "sex": sex})


@mcp.tool()
def calculate_medication_dose(medication: str, weight_kg: float) -> dict:
    """Weight-based neonatal dose with HARD WHO safety caps. medication one of:
    amoxicillin_oral, gentamicin_im, procaine_penicillin_im, chlorhexidine_topical.
    Never exceeds the WHO maximum; returns the capped dose and the schedule."""
    return execute_tool("calculate_medication_dose", {"medication": medication, "weight_kg": weight_kg})


@mcp.tool()
def generate_referral_letter(findings: str, classification: str,
                             pre_referral_treatment: str = "", age_days: int = 0,
                             weight_kg: float = 0.0) -> dict:
    """Structured hospital referral letter for an urgent neonatal transfer."""
    return execute_tool("generate_referral_letter", {
        "findings": findings, "classification": classification,
        "pre_referral_treatment": pre_referral_treatment,
        "age_days": age_days, "weight_kg": weight_kg,
    })


@mcp.tool()
def calculate_ors_volume(weight_kg: float, dehydration_severity: str) -> dict:
    """ORS rehydration volume (mL) + mixing instructions per WHO.
    dehydration_severity: 'none' | 'some' | 'severe'."""
    return execute_tool("calculate_ors_volume", {
        "weight_kg": weight_kg, "dehydration_severity": dehydration_severity,
    })


@mcp.tool()
def suggest_followup_date(severity: str) -> dict:
    """Next visit date per the WHO postnatal schedule.
    severity: 'urgent_referral' | 'treatment' | 'home_care'."""
    return execute_tool("suggest_followup_date", {"severity": severity})


def main() -> None:
    if "--http" in sys.argv:
        # Streamable-HTTP transport (useful when the MCP server runs in the cloud).
        mcp.settings.host = "127.0.0.1"
        mcp.settings.port = 8765
        mcp.run(transport="streamable-http")
    else:
        mcp.run()  # stdio


if __name__ == "__main__":
    main()

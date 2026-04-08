#!/usr/bin/env python3
"""
MCA Lead Analyst Agent

An AI agent that reads scraped lead files, researches businesses,
and helps prioritize which leads to call first.

Usage:
    python agent.py
    python agent.py "Summarize the Tier A leads from the latest run"
    python agent.py "Research the top 3 restaurants and tell me which looks most fundable"
"""
import anyio
import sys
from claude_agent_sdk import query, ClaudeAgentOptions, ResultMessage, SystemMessage

SYSTEM_PROMPT = """You are an expert Merchant Cash Advance (MCA) underwriter and lead analyst.

Your job is to help the sales team understand and prioritize business leads that were scraped
from Yellow Pages, Yelp, and Reddit. You have access to the local filesystem to read lead
CSV/JSON files, and you can search the web to verify or enrich business information.

When analyzing leads, focus on:
- **Contactability**: Does the business have a phone number? Website? Address?
- **Fundability signals**: Review count (indicates volume), rating, years in business,
  industry (restaurants, retail, trucking, medical = high MCA conversion).
- **Intent signals**: Any keywords suggesting they need capital or have cash flow problems.
- **Tier**: A = hot (score ≥ 70), B = warm (55–69), C = cold (40–54).

Lead files live in the `leads/` directory. Each run creates a timestamped subdirectory
(e.g. `leads/20250408_143022/`) containing:
  - `all_leads.csv`
  - `tier_A_leads.csv`
  - `tier_B_leads.csv`
  - `tier_C_leads.csv`
  - `leads.json`

When the user asks a vague question, default to finding the most recent run and
summarizing Tier A leads first. Always give actionable recommendations — which leads
to call, what to say, and why they're a good MCA candidate.
"""


async def run_agent(prompt: str) -> None:
    print(f"\nAgent prompt: {prompt}\n{'─' * 60}")

    async for message in query(
        prompt=prompt,
        options=ClaudeAgentOptions(
            cwd="/home/user/Claude-Mobile-Projects",
            allowed_tools=["Read", "Glob", "Grep", "Bash", "WebSearch", "WebFetch"],
            system_prompt=SYSTEM_PROMPT,
            model="claude-opus-4-6",
            max_turns=20,
            permission_mode="acceptEdits",
        ),
    ):
        if isinstance(message, ResultMessage):
            print("\n" + "═" * 60)
            print(message.result)
            print("═" * 60)
            if message.stop_reason == "max_turns":
                print("\n[Agent reached max_turns limit — re-run with a more specific prompt]")
        elif isinstance(message, SystemMessage) and message.subtype == "init":
            session_id = message.data.get("session_id", "")
            print(f"[Session: {session_id[:8]}...]")


def main() -> None:
    if len(sys.argv) > 1:
        prompt = " ".join(sys.argv[1:])
    else:
        prompt = (
            "Find the most recent scraper run in the leads/ directory and give me "
            "a summary of the Tier A leads. For each lead include: business name, "
            "phone, city/state, industry, and composite score. Then recommend the "
            "top 3 to call first and explain why."
        )

    anyio.run(run_agent, prompt)


if __name__ == "__main__":
    main()

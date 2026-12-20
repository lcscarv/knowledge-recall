# /// script
# requires-python = ">=3.12"
# dependencies = ["claude-agent-sdk==0.2.200"]
# ///
"""A Claude Agent SDK agent that uses the recall knowledge base, asking before every write.

Reads run freely (allowed_tools). Any other tool call goes to can_use_tool, which shows
what would be written and runs it only after you approve it in the terminal.

    uv run --script examples/agent_sdk_recall.py --kb-dir ~/notes "What did I study about Docker?"
    uv run --script examples/agent_sdk_recall.py --kb-dir ~/notes --read-only "..."

Needs ANTHROPIC_API_KEY. RECALL_MODEL picks the model (default claude-opus-5-5).
"""

import argparse
import asyncio
import json
import os
import warnings
from pathlib import Path

from claude_agent_sdk import (
    AssistantMessage,
    CanUseToolShadowedWarning,
    ClaudeAgentOptions,
    PermissionResultAllow,
    PermissionResultDeny,
    ResultMessage,
    TextBlock,
    ToolUseBlock,
    query,
)

SERVER = Path(__file__).resolve().parent.parent / "plugin" / "server" / "kb_server.py"
READ_TOOLS = ["list_topics", "list_tags", "get_summary", "get_section", "get_apply", "search_notes"]
# The read tools skip can_use_tool on purpose (allowed_tools): only writes need approval.
warnings.filterwarnings("ignore", category=CanUseToolShadowedWarning)

SYSTEM = (
    "You answer from the user's personal study notes, using the recall tools. "
    "Look things up before answering. Save or change notes only when the user asks."
)


async def approve(tool_name: str, tool_input: dict, context) -> PermissionResultAllow | PermissionResultDeny:
    """Called for every tool not in allowed_tools: here, the recall write tools."""
    print(f"\n{tool_name} wants to change your notes:")
    print(json.dumps(tool_input, indent=2, ensure_ascii=False))
    answer = await asyncio.to_thread(input, "Approve? [y/N] ")
    if answer.strip().lower() in {"y", "yes"}:
        return PermissionResultAllow()
    return PermissionResultDeny(message="The user rejected this change. Do not retry it.")


def options(kb_dir: Path, read_only: bool) -> ClaudeAgentOptions:
    env = {"KB_DIR": str(kb_dir), "FASTMCP_LOG_LEVEL": "WARNING"}
    if read_only:
        env["KB_READ_ONLY"] = "1"
    return ClaudeAgentOptions(
        model=os.environ.get("RECALL_MODEL", "claude-opus-5-5"),
        system_prompt=SYSTEM,
        tools=[],  # no built-in tools (Bash, Read, Edit...): only the recall server
        mcp_servers={
            "recall": {
                "type": "stdio",
                "command": "uv",
                "args": ["run", "--quiet", "--script", str(SERVER)],
                "env": env,
            }
        },
        strict_mcp_config=True,  # ignore other MCP servers configured on this machine
        setting_sources=[],  # ignore ~/.claude and project settings: same behaviour everywhere
        env={"CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"},  # nor Claude Code's memory of the current folder
        allowed_tools=[f"mcp__recall__{name}" for name in READ_TOOLS],
        can_use_tool=approve,
        max_turns=10,
    )


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("prompt")
    parser.add_argument("--kb-dir", type=Path, default=os.environ.get("KB_DIR"), required="KB_DIR" not in os.environ)
    parser.add_argument("--read-only", action="store_true", help="hide the write tools (KB_READ_ONLY=1)")
    args = parser.parse_args()

    async for message in query(prompt=args.prompt, options=options(args.kb_dir.expanduser(), args.read_only)):
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if isinstance(block, ToolUseBlock):
                    print(f"[tool] {block.name.removeprefix('mcp__recall__')}")
                elif isinstance(block, TextBlock):
                    print(block.text)
        elif isinstance(message, ResultMessage):
            cost = f"${message.total_cost_usd:.4f}" if message.total_cost_usd is not None else "n/a"
            print(f"\n[{message.num_turns} turns, cost {cost}]")


if __name__ == "__main__":
    asyncio.run(main())

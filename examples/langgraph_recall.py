# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "langchain==1.7.0",
#     "langchain-anthropic==1.9.1",
#     "langchain-mcp-adapters==0.3.2",
#     "langgraph==1.3.5",
# ]
# ///
"""A LangGraph agent that uses the recall knowledge base, asking before every write.

Reads run freely. A write (create_topic, save_section, ...) pauses the graph with an
interrupt and runs only after you approve it in the terminal.

    uv run --script examples/langgraph_recall.py --kb-dir ~/notes "What did I study about Docker?"
    uv run --script examples/langgraph_recall.py --kb-dir ~/notes --read-only "..."
    uv run --script examples/langgraph_recall.py --kb-dir /tmp/kb --dry-run "anything"

Needs ANTHROPIC_API_KEY, except with --dry-run, where a scripted model lists the topics and
then tries to create one, so you can see the approval step without a key.
RECALL_MODEL picks the model (default claude-opus-5-5).
"""

import argparse
import asyncio
import json
import os
from pathlib import Path

from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

SERVER = Path(__file__).resolve().parent.parent / "plugin" / "server" / "kb_server.py"
WRITE_TOOLS = {
    "create_topic",
    "set_topic_tags",
    "add_tag",
    "remove_tag",
    "save_section",
    "write_topic_file",
    "delete_section",
    "rename_section",
    "rename_topic",
    "rebuild_index",
    "build_notes_page",
}
SYSTEM = (
    "You answer from the user's personal study notes, using the recall tools. "
    "Look things up before answering. Save or change notes only when the user asks."
)


def recall_connection(kb_dir: Path, read_only: bool) -> dict:
    # The server gets only what it needs: no API key or other secrets from this process.
    env = {
        "PATH": os.environ["PATH"],
        "HOME": os.environ["HOME"],
        "KB_DIR": str(kb_dir),
        "FASTMCP_LOG_LEVEL": "WARNING",
    }
    if read_only:
        env["KB_READ_ONLY"] = "1"
    command = ["run", "--quiet", "--script", str(SERVER)]
    return {"recall": {"transport": "stdio", "command": "uv", "args": command, "env": env}}


class ScriptedModel(GenericFakeChatModel):
    """--dry-run: replays fixed replies instead of calling Claude."""

    def bind_tools(self, tools, **kwargs):
        return self


def dry_run_model() -> ScriptedModel:
    replies = [
        AIMessage(content="", tool_calls=[{"name": "list_topics", "args": {}, "id": "call-1"}]),
        AIMessage(
            content="",
            tool_calls=[
                {
                    "name": "create_topic",
                    "args": {"topic": "k8s", "description": "Pods", "tags": ["containers"]},
                    "id": "call-2",
                }
            ],
        ),
        AIMessage(content="Done."),
    ]
    return ScriptedModel(messages=iter(replies))


def build_agent(model, tools):
    gated = {t.name: {"allowed_decisions": ["approve", "reject"]} for t in tools if t.name in WRITE_TOOLS}
    return create_agent(
        model,
        tools=tools,
        system_prompt=SYSTEM,
        middleware=[HumanInTheLoopMiddleware(interrupt_on=gated, interrupt_mode="per_call")],
        checkpointer=InMemorySaver(),  # an interrupt needs somewhere to keep the paused run
    )


def ask(request: dict) -> dict:
    print(f"\n{request['name']} wants to change your notes:")
    print(json.dumps(request["args"], indent=2, ensure_ascii=False))
    if input("Approve? [y/N] ").strip().lower() in {"y", "yes"}:
        return {"type": "approve"}
    return {"type": "reject", "message": "The user rejected this change. Do not retry it."}


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("prompt")
    parser.add_argument("--kb-dir", type=Path, default=os.environ.get("KB_DIR"), required="KB_DIR" not in os.environ)
    parser.add_argument("--read-only", action="store_true", help="hide the write tools (KB_READ_ONLY=1)")
    parser.add_argument("--dry-run", action="store_true", help="scripted model, no API key needed")
    args = parser.parse_args()

    if args.dry_run:
        model = dry_run_model()
    else:
        from langchain_anthropic import ChatAnthropic

        model = ChatAnthropic(model=os.environ.get("RECALL_MODEL", "claude-opus-5-5"))

    client = MultiServerMCPClient(recall_connection(args.kb_dir.expanduser(), args.read_only))
    # One server process for the whole run; client.get_tools() would start one per tool call.
    async with client.session("recall") as session:
        agent = build_agent(model, await load_mcp_tools(session))
        config = {"configurable": {"thread_id": "recall-example"}}
        result = await agent.ainvoke({"messages": [{"role": "user", "content": args.prompt}]}, config, version="v2")
        while result.interrupts:
            answers = {i.id: ask(i.value) for i in result.interrupts}
            result = await agent.ainvoke(Command(resume=answers), config, version="v2")

    for message in result.value["messages"]:
        for call in getattr(message, "tool_calls", None) or []:
            print(f"[tool] {call['name']}")
    print("\n" + result.value["messages"][-1].text)


if __name__ == "__main__":
    asyncio.run(main())

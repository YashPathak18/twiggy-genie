"""Chat with Genie in a terminal: uv run python -m app.agent --city Pune --diet veg"""

import argparse
import asyncio

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from app.agent.llm import GeminiLLM, LLMError
from app.agent.loop import Agent
from app.agent.mcp_client import McpToolClient
from app.core.config import get_settings


async def chat(args: argparse.Namespace) -> None:
    settings = get_settings()
    if settings.gemini_api_key is None:
        raise SystemExit("Set GEMINI_API_KEY in backend/.env")
    profile = {
        "diet": args.diet,
        "allergens": [a for a in args.allergens.split(",") if a],
        "city": args.city,
        "budget": args.budget,
    }
    async with httpx2.AsyncClient(timeout=30) as http:
        response = await http.post(f"{args.url}/api/eval/token", json=profile)
        response.raise_for_status()
        http.headers["Authorization"] = f"Bearer {response.json()['token']}"
        async with Client(streamable_http_client(f"{args.url}/mcp", http_client=http)) as mcp:
            llm = GeminiLLM(settings.gemini_api_key.get_secret_value(), settings.gemini_model)
            agent = Agent(llm, McpToolClient(mcp))
            print("Genie is ready. Ctrl+C to quit.")
            while True:
                text = (await asyncio.to_thread(input, "\nYou: ")).strip()
                if not text:
                    continue
                try:
                    turn = await agent.handle(text)
                except LLMError as error:
                    print(f"[model error] {error}")
                    continue
                for step in turn.trace:
                    print(f"  [{step.tool} {step.arguments} -> {step.outcome}]")
                print(f"Genie: {turn.reply}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--city", default="Pune")
    parser.add_argument("--diet", default="veg")
    parser.add_argument("--allergens", default="", help="comma-separated")
    parser.add_argument("--budget", type=int, default=500)
    try:
        asyncio.run(chat(parser.parse_args()))
    except (KeyboardInterrupt, EOFError):
        print()


if __name__ == "__main__":
    main()

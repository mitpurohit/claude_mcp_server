import asyncio
import logging
import os
import shutil
import sys
from dotenv import load_dotenv
from contextlib import AsyncExitStack

from mcp_client import MCPClient
from core.claude import Claude

from core.cli_chat import CliChat
from core.cli import CliApp

load_dotenv()

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "DEBUG"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# Anthropic Config
claude_model = os.getenv("CLAUDE_MODEL", "")
anthropic_api_key = os.getenv("ANTHROPIC_API_KEY", "")
logger.debug("Loaded CLAUDE_MODEL=%s", claude_model)
logger.debug("USE_UV=%s", os.getenv("USE_UV", "0"))


assert claude_model, "Error: CLAUDE_MODEL cannot be empty. Update .env"
assert anthropic_api_key, (
    "Error: ANTHROPIC_API_KEY cannot be empty. Update .env"
)


def build_server_command(script_path: str) -> tuple[str, list[str]]:
    use_uv = os.getenv("USE_UV", "0") == "1"
    if use_uv and shutil.which("uv"):
        command, args = "uv", ["run", script_path]
    else:
        command, args = "python", [script_path]
    logger.debug("Selected server command=%s args=%s use_uv=%s", command, args, use_uv)
    return command, args


async def main():
    claude_service = Claude(model=claude_model)

    server_scripts = sys.argv[1:]
    clients = {}

    logger.debug("Starting application with server_scripts=%s", server_scripts)
    command, args = build_server_command("mcp_server.py")

    async with AsyncExitStack() as stack:
        logger.debug("Connecting doc_client using %s %s", command, args)
        doc_client = await stack.enter_async_context(
            MCPClient(command=command, args=args)
        )
        clients["doc_client"] = doc_client
        logger.debug("Connected doc_client successfully")

        for i, server_script in enumerate(server_scripts):
            client_id = f"client_{i}_{server_script}"
            command, args = build_server_command(server_script)
            logger.debug("Connecting %s using %s %s", client_id, command, args)
            client = await stack.enter_async_context(
                MCPClient(command=command, args=args)
            )
            clients[client_id] = client
            logger.debug("Connected %s successfully", client_id)

        chat = CliChat(
            doc_client=doc_client,
            clients=clients,
            claude_service=claude_service,
        )

        cli = CliApp(chat)
        await cli.initialize()
        await cli.run()


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    asyncio.run(main())

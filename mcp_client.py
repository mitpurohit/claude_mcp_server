import logging
import sys
import asyncio
from typing import Optional, Any
from contextlib import AsyncExitStack
from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client

import json
from pydantic import AnyUrl

logger = logging.getLogger(__name__)


class MCPClient:
    def __init__(
        self,
        command: str,
        args: list[str],
        env: Optional[dict] = None,
    ):
        self._command = command
        self._args = args
        self._env = env
        self._session: Optional[ClientSession] = None
        self._exit_stack: AsyncExitStack = AsyncExitStack()

    async def connect(self):
        logger.debug(
            "Connecting MCP server command=%s args=%s env=%s",
            self._command,
            self._args,
            self._env,
        )
        server_params = StdioServerParameters(
            command=self._command,
            args=self._args,
            env=self._env,
        )
        stdio_transport = await self._exit_stack.enter_async_context(
            stdio_client(server_params)
        )
        _stdio, _write = stdio_transport
        self._session = await self._exit_stack.enter_async_context(
            ClientSession(_stdio, _write)
        )
        await self._session.initialize()
        logger.debug("MCP session initialized successfully")

    def session(self) -> ClientSession:
        if self._session is None:
            raise ConnectionError(
                "Client session not initialized or cache not populated. Call connect_to_server first."
            )
        return self._session

    # async def list_tools(self) -> list[types.Tool]:
    #     # TODO: Return a list of tools defined by the MCP server
    #     return []

    # async def call_tool(
    #     self, tool_name: str, tool_input: dict
    # ) -> types.CallToolResult | None:
    #     # TODO: Call a particular tool and return the result
    #     return None

    # async def list_prompts(self) -> list[types.Prompt]:
    #     # TODO: Return a list of prompts defined by the MCP server
    #     return []

    # async def get_prompt(self, prompt_name, args: dict[str, str]):
    #     # TODO: Get a particular prompt defined by the MCP server
    #     return []

    # async def read_resource(self, uri: str) -> Any:
    #     # TODO: Read a resource, parse the contents and return it
    #     return []

    async def list_tools(self) -> list[types.Tool]:
        logger.debug("Listing tools from MCP server")
        result = await self.session().list_tools()
        logger.debug("Received %d tools", len(result.tools))
        return result.tools

    async def call_tool(
        self, tool_name: str, tool_input
    ) -> types.CallToolResult | None:
        logger.debug("Calling tool %s with input %s", tool_name, tool_input)
        result = await self.session().call_tool(tool_name, tool_input)
        logger.debug("Tool %s completed", tool_name)
        return result

    async def list_prompts(self) -> list[types.Prompt]:
        logger.debug("Listing prompts from MCP server")
        result = await self.session().list_prompts()
        logger.debug("Received %d prompts", len(result.prompts))
        return result.prompts

    async def get_prompt(self, prompt_name, args: dict[str, str]):
        logger.debug("Getting prompt %s with args %s", prompt_name, args)
        result = await self.session().get_prompt(prompt_name, args)
        logger.debug("Received prompt messages count=%d", len(result.messages))
        return result.messages

    async def read_resource(self, uri: str) -> Any:
        logger.debug("Reading resource %s", uri)
        result = await self.session().read_resource(AnyUrl(uri))
        resource = result.contents[0]

        if isinstance(resource, types.TextResourceContents):
            if resource.mimeType == "application/json":
                return json.loads(resource.text)

            return resource.text

    async def cleanup(self):
        logger.debug("Cleaning up MCPClient session")
        await self._exit_stack.aclose()
        self._session = None

    async def __aenter__(self):
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.cleanup()


# For testing
async def main():
    async with MCPClient(
        # If using Python without UV, update command to 'python' and remove "run" from args.
        command="python",
        args=["mcp_server.py"],
    ) as _client:
        pass


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    asyncio.run(main())

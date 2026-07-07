import logging

from core.claude import Claude
from mcp_client import MCPClient
from core.tools import ToolManager
from anthropic.types import MessageParam

logger = logging.getLogger(__name__)


class Chat:
    def __init__(self, claude_service: Claude, clients: dict[str, MCPClient]):
        self.claude_service: Claude = claude_service
        self.clients: dict[str, MCPClient] = clients
        self.messages: list[MessageParam] = []

    async def _process_query(self, query: str):
        logger.debug("Processing query: %s", query)
        self.messages.append({"role": "user", "content": query})

    async def run(
        self,
        query: str,
    ) -> str:
        final_text_response = ""

        await self._process_query(query)

        while True:
            tools = await ToolManager.get_all_tools(self.clients)
            logger.debug("Calling Claude with %d messages and %d tools", len(self.messages), len(tools))
            response = self.claude_service.chat(
                messages=self.messages,
                tools=tools,
            )

            logger.debug(
                "Received Claude response stop_reason=%s", getattr(response, "stop_reason", None)
            )
            self.claude_service.add_assistant_message(self.messages, response)

            if response.stop_reason == "tool_use":
                logger.debug("Response requires tool use")
                print(self.claude_service.text_from_message(response))
                tool_result_parts = await ToolManager.execute_tool_requests(
                    self.clients, response
                )

                self.claude_service.add_user_message(
                    self.messages, tool_result_parts
                )
            else:
                final_text_response = self.claude_service.text_from_message(
                    response
                )
                logger.debug("Final response text length=%d", len(final_text_response))
                break

        return final_text_response

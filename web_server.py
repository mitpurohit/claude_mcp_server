import asyncio
import logging
import os
import shutil
import sys
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from core.cli_chat import CliChat
from core.claude import Claude
from mcp_client import MCPClient

load_dotenv()

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "DEBUG"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(title="Claude MCP Web API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

claude_model = os.getenv("CLAUDE_MODEL", "")
anthropic_api_key = os.getenv("ANTHROPIC_API_KEY", "")

if not claude_model:
    raise RuntimeError("Error: CLAUDE_MODEL cannot be empty. Update .env")
if not anthropic_api_key:
    raise RuntimeError("Error: ANTHROPIC_API_KEY cannot be empty. Update .env")

def build_server_command(script_path: str) -> tuple[str, list[str]]:
    if os.getenv("USE_UV", "0") == "1" and shutil.which("uv"):
        return "uv", ["run", script_path]
    return "python", [script_path]


def _prompt_to_dict(prompt: Any) -> dict[str, Any]:
    args = []
    if hasattr(prompt, "arguments") and prompt.arguments is not None:
        for arg in prompt.arguments:
            args.append(
                {
                    "name": getattr(arg, "name", None),
                    "description": getattr(arg, "description", None),
                }
            )
    return {
        "name": getattr(prompt, "name", None),
        "description": getattr(prompt, "description", None),
        "arguments": args,
    }


class ChatRequest(BaseModel):
    message: str


class FormSubmitRequest(BaseModel):
    form_data: dict[str, Any]


class GenericResponse(BaseModel):
    status: str
    detail: str | None = None
    reply: str | None = None


async def _create_backend() -> CliChat:
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

    command, args = build_server_command("mcp_server.py")
    logger.debug("Creating backend with command=%s args=%s", command, args)
    doc_client = MCPClient(command=command, args=args)
    await doc_client.connect()

    clients = {"doc_client": doc_client}
    claude_service = Claude(model=claude_model)
    chat = CliChat(doc_client=doc_client, clients=clients, claude_service=claude_service)
    return chat


@app.on_event("startup")
async def startup_event():
    logger.debug("Starting FastAPI application")
    app.state.chat = await _create_backend()
    logger.debug("Backend chat service initialized")


@app.on_event("shutdown")
async def shutdown_event():
    chat: CliChat = app.state.chat
    if chat and hasattr(chat, "clients"):
        doc_client = chat.clients.get("doc_client")
        if doc_client:
            await doc_client.cleanup()


@app.get("/status")
async def status():
    return {"status": "ok", "model": claude_model}


@app.get("/prompts")
async def get_prompts():
    chat: CliChat = app.state.chat
    prompts = await chat.list_prompts()
    return [_prompt_to_dict(p) for p in prompts]


@app.get("/documents")
async def get_documents():
    chat: CliChat = app.state.chat
    return await chat.list_docs_ids()


@app.get("/documents/{doc_id}")
async def get_document(doc_id: str):
    chat: CliChat = app.state.chat
    try:
        return await chat.get_doc_content(doc_id)
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/chat", response_model=GenericResponse)
async def chat_endpoint(request: ChatRequest):
    logger.debug("Received chat request: %s", request.message)
    chat: CliChat = app.state.chat
    try:
        reply = await chat.run(request.message)
        logger.debug("Chat reply length=%d", len(reply) if reply else 0)
        return GenericResponse(status="ok", reply=reply)
    except Exception as e:
        logger.exception("Chat endpoint error")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/forms/submit", response_model=GenericResponse)
async def submit_form(request: FormSubmitRequest):
    logger.debug("Received form submission: %s", request.form_data)
    # In your Angular app, call this endpoint once the form is complete.
    # You can extend this to save data, validate it, or send it to another service.
    return GenericResponse(
        status="ok",
        detail="Form data received successfully.",
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("web_server:app", host="0.0.0.0", port=8000)

import argparse
import os
from typing import Literal

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations

from .api import Hrlink, HrlinkError

Status = Literal["DRAFT", "IN_PROCESS", "AWAITING_MY_SIGNING", "COMPLETED",
                 "REJECTED", "DELETED", "ANNULLED"]


def create_server(api: Hrlink) -> FastMCP:
    server = FastMCP("hrlink-toolkit")
    read_only = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True)

    @server.tool(annotations=read_only)
    def check_connection() -> dict:
        """Проверить токен HRlink и получить идентификаторы доступных пространств."""
        try:
            return api.check_connection()
        except HrlinkError as error:
            raise ToolError(str(error)) from None

    @server.tool(annotations=read_only)
    def document_status(client_id: str, document_id: str) -> dict:
        """Получить признаки и даты подписания документа HRlink по двум UUID."""
        try:
            return api.document(client_id, document_id)
        except HrlinkError as error:
            raise ToolError(str(error)) from None

    @server.tool(annotations=read_only)
    def documents_registry(client_id: str, legal_entity_id: str, limit: int = 10,
                           offset: int = 0, status: Status | None = None) -> dict:
        """Прочитать одну страницу реестра документов HRlink по юрлицу, максимум 50 строк."""
        try:
            return api.documents(client_id, legal_entity_id, limit, offset, status)
        except HrlinkError as error:
            raise ToolError(str(error)) from None

    return server


def main():
    parser = argparse.ArgumentParser(description="Локальный MCP-сервер HRlink")
    parser.add_argument("--host", default=os.environ.get("HRLINK_HOST", ""))
    args = parser.parse_args()
    try:
        api = Hrlink(args.host)
    except HrlinkError as error:
        parser.error(str(error))
    create_server(api).run()

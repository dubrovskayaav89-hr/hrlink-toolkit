import asyncio
import json
from email.message import Message
from io import BytesIO
from pathlib import Path
import subprocess
import sys
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from hrlink_toolkit.api import Hrlink, HrlinkError


HOST = "sample.hr-link.ru"
CLIENT = "12345678-1234-1234-1234-123456789abc"
DOCUMENT = "22345678-1234-1234-1234-123456789abc"
ENTITY = "32345678-1234-1234-1234-123456789abc"
CLI = Path(sys.executable).parent / ("hrlink.exe" if sys.platform == "win32" else "hrlink")


def response(payload):
    stream = BytesIO(json.dumps(payload).encode())
    stream.headers = Message()
    stream.headers["Content-Type"] = "application/json"
    return stream


class ToolkitTests(TestCase):
    def setUp(self):
        self.api = Hrlink(HOST)
        mock_token = patch("hrlink_toolkit.api.token_for", return_value="fake-token")
        self.addCleanup(mock_token.stop)
        mock_token.start()

    def test_connection_discards_personal_data(self):
        payload = {"result": True, "currentUser": {
            "personalData": {"email": "fake@example.org"},
            "clientUsers": [{"client": {"id": CLIENT, "name": "Sample"}}],
        }}
        with patch.object(self.api.opener, "open", return_value=response(payload)) as request:
            self.assertEqual(self.api.check_connection(), {"connected": True, "clientIds": [CLIENT]})
        sent = request.call_args.args[0]
        self.assertEqual(sent.full_url, f"https://{HOST}/api/v2/currentUser")
        self.assertEqual(sent.get_header("User-api-token"), "fake-token")

    def test_registry_filters_and_safe_response(self):
        row = {"id": DOCUMENT, "draft": False, "signed": False, "notice": "Private", "sentDate": "2025-01-16T10:30:00Z"}
        with patch.object(self.api.opener, "open", return_value=response({"result": True, "documents": [row]})) as request:
            result = self.api.documents(CLIENT, ENTITY, 10, 20, "IN_PROCESS")
        sent = request.call_args.args[0]
        self.assertEqual(sent.get_method(), "POST")
        self.assertEqual(json.loads(sent.data), {
            "limit": 10, "offset": 20, "legalEntityIds": [ENTITY], "documentStatuses": ["IN_PROCESS"],
        })
        self.assertEqual(result["documents"], [{
            "documentId": DOCUMENT, "draft": False, "signed": False, "sentDate": "2025-01-16T10:30:00Z",
        }])

    def test_detail_and_invalid_id(self):
        payload = {"result": True, "document": {"documentId": DOCUMENT, "signed": True, "employees": ["Private"]}}
        with patch.object(self.api.opener, "open", return_value=response(payload)) as request:
            self.assertEqual(self.api.document(CLIENT, DOCUMENT), {"documentId": DOCUMENT, "signed": True})
            with self.assertRaises(HrlinkError):
                self.api.document(CLIENT, "../unexpected")
        request.assert_called_once()
        self.assertEqual(request.call_args.args[0].get_method(), "GET")

    def test_rejects_redirect_and_hides_server_error_body(self):
        redirect = HTTPError("https://sample.hr-link.ru", 302, "Private", {}, BytesIO(b"Private"))
        with patch.object(self.api.opener, "open", side_effect=redirect):
            with self.assertRaisesRegex(HrlinkError, "HTTP 302"):
                self.api.check_connection()
        with patch.object(self.api.opener, "open", return_value=response({"result": False, "errorMessage": "Private"})):
            with self.assertRaisesRegex(HrlinkError, "^HRlink .*запрос\\.$"):
                self.api.check_connection()

    def test_cli_and_mcp_entrypoints(self):
        result = subprocess.run([str(CLI), "--help"], capture_output=True, check=True)
        self.assertIn(b"set-token", result.stdout)
        result = subprocess.run(
            [str(CLI), "--host", HOST, "document", CLIENT, "../invalid"],
            capture_output=True,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn(b"documentId", result.stderr)

        async def verify():
            params = StdioServerParameters(
                command=sys.executable, args=["-c", "from hrlink_toolkit.server import main; main()", "--host", HOST],
            )
            async with stdio_client(params) as streams:
                async with ClientSession(*streams) as session:
                    await session.initialize()
                    listing = await session.list_tools()
                    self.assertEqual(
                        {tool.name for tool in listing.tools},
                        {"check_connection", "document_status", "documents_registry"},
                    )
                    self.assertTrue(all(tool.annotations.readOnlyHint for tool in listing.tools))
                    result = await session.call_tool("document_status", {
                        "client_id": CLIENT, "document_id": "../invalid",
                    })
                    self.assertTrue(result.isError)
                    self.assertIn("documentId", result.content[0].text)

        asyncio.run(verify())

"""Documented HRlink operations shared by the two entry points."""
import json
import os
import re
import sys
from datetime import date, datetime
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import UUID

STATUSES = (
    "DRAFT", "IN_PROCESS", "AWAITING_MY_SIGNING", "COMPLETED",
    "REJECTED", "DELETED", "ANNULLED",
)
DOCUMENT_FLAGS = ("draft", "signed", "rejected", "deleted", "failed")
DOCUMENT_DATES = (
    "date", "createdDate", "sentDate", "statusLastModifiedDate",
    "lastSignedDate", "docflowFinishedDate", "annulledDate",
    "fileConversionFailedDate",
)


class HrlinkError(Exception):
    pass


class RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def checked_host(host: str) -> str:
    host = host.strip().lower()
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.(?:hr-link\.ru|myhrlink\.ru)", host):
        raise HrlinkError("Укажите домен вида company.hr-link.ru или company.myhrlink.ru.")
    return host


def credential_store():
    from keyring.backends.Windows import WinVaultKeyring

    return WinVaultKeyring()


def token_for(host: str) -> str:
    token = os.environ.get("HRLINK_USER_API_TOKEN")
    if not token and sys.platform == "win32":
        try:
            token = credential_store().get_password("hrlink-toolkit", host)
        except Exception:
            raise HrlinkError("Нет доступа к диспетчеру учётных данных Windows.") from None
    if not token:
        raise HrlinkError("Для этого домена нужен токен. В Windows выполните hrlink --host ДОМЕН set-token.")
    if not re.fullmatch(r"[!-~]+", token):
        raise HrlinkError("Токен содержит недопустимые символы.")
    return token


def uuid_value(value: str, label: str) -> str:
    try:
        return str(UUID(value))
    except (ValueError, AttributeError, TypeError):
        raise HrlinkError(f"{label}: требуется UUID (идентификатор HRlink).") from None


def unexpected():
    return HrlinkError("Ответ HRlink отличается от ожидаемой схемы.")


def document_summary(document: dict) -> dict:
    if not isinstance(document, dict):
        raise unexpected()
    summary = {"documentId": uuid_value(document.get("id") or document.get("documentId"), "documentId")}
    for key in DOCUMENT_FLAGS:
        if type(document.get(key)) is bool:
            summary[key] = document[key]
    for key in DOCUMENT_DATES:
        value = document.get(key)
        if isinstance(value, str) and len(value) <= 40:
            try:
                date.fromisoformat(value) if key == "date" else datetime.fromisoformat(value)
            except ValueError:
                raise unexpected() from None
            summary[key] = value
    return summary


class Hrlink:
    def __init__(self, host: str):
        self.host = checked_host(host)
        self.opener = build_opener(ProxyHandler({}), RejectRedirects())

    def _request(self, path: str, body: dict | None = None) -> dict:
        headers = {"Accept": "application/json", "User-Api-Token": token_for(self.host)}
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = Request(f"https://{self.host}{path}", data=data, headers=headers)
        try:
            with self.opener.open(request, timeout=20) as response:
                if response.headers.get_content_type() != "application/json":
                    raise HrlinkError("HRlink вернул ответ в неожиданном формате.")
                raw = response.read(8_000_001)
                if len(raw) > 8_000_000:
                    raise HrlinkError("Ответ HRlink слишком большой. Уменьшите размер страницы.")
                payload = json.loads(raw)
        except HTTPError as error:
            code = error.code
            error.close()
            messages = {
                401: "проверьте срок действия токена и домен",
                403: "проверьте права пользователя в нужном пространстве и юрлице",
                404: "проверьте идентификаторы и доступ к записи",
                429: "дождитесь снижения нагрузки и повторите запрос",
            }
            detail = messages.get(code, "перенаправление заблокировано" if 300 <= code < 400 else "запрос отклонён")
            raise HrlinkError(f"HTTP {code}: {detail}.") from None
        except (OSError, URLError):
            raise HrlinkError("Не удалось получить ответ HRlink. Проверьте доступность сети и домена.") from None
        except (UnicodeError, ValueError):
            raise unexpected() from None
        if not isinstance(payload, dict) or type(payload.get("result")) is not bool:
            raise unexpected()
        if not payload["result"]:
            code = payload.get("errorCode")
            if isinstance(code, str) and re.fullmatch(r"[0-9.]{1,15}", code):
                raise HrlinkError(f"HRlink отклонил запрос. Код: {code}.")
            raise HrlinkError("HRlink отклонил запрос.")
        return payload

    def check_connection(self) -> dict:
        payload = self._request("/api/v2/currentUser")
        current = payload.get("currentUser")
        clients = current.get("clientUsers") if isinstance(current, dict) else None
        if not isinstance(clients, list):
            raise unexpected()
        ids = []
        for item in clients:
            client = item.get("client") if isinstance(item, dict) else None
            if not isinstance(client, dict):
                raise unexpected()
            ids.append(uuid_value(client.get("id"), "clientId"))
        return {"connected": True, "clientIds": list(dict.fromkeys(ids))}

    def document(self, client_id: str, document_id: str) -> dict:
        client = uuid_value(client_id, "clientId")
        document = uuid_value(document_id, "documentId")
        payload = self._request(f"/api/v1/clients/{client}/documents/{document}")
        return document_summary(payload.get("document"))

    def documents(self, client_id: str, legal_entity_id: str, limit: int = 10,
                  offset: int = 0, status: str | None = None) -> dict:
        client = uuid_value(client_id, "clientId")
        entity = uuid_value(legal_entity_id, "legalEntityId")
        if type(limit) is not int or not 1 <= limit <= 50:
            raise HrlinkError("limit должен быть целым числом от 1 до 50.")
        if type(offset) is not int or not 0 <= offset <= 2_147_483_647:
            raise HrlinkError("offset должен быть целым неотрицательным числом до 2147483647.")
        body = {"limit": limit, "offset": offset, "legalEntityIds": [entity]}
        if status is not None:
            if status not in STATUSES:
                raise HrlinkError("Укажите статус из списка справки.")
            body["documentStatuses"] = [status]
        rows = self._request(f"/api/v1/clients/{client}/documents/hrRegistry", body).get("documents")
        if not isinstance(rows, list):
            raise unexpected()
        return {"offset": offset, "limit": limit, "documents": [document_summary(row) for row in rows]}

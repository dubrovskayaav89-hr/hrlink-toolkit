import argparse
from getpass import getpass
import json
import os
import sys

from .api import Hrlink, HrlinkError, STATUSES, credential_store


def main():
    parser = argparse.ArgumentParser(description="HRlink: проверка доступа и чтение статусов.")
    parser.add_argument("--host", default=os.environ.get("HRLINK_HOST", ""), help="Домен кабинета HRlink")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check", help="Проверить доступ и вывести идентификаторы пространств")
    commands.add_parser("set-token", help="Сохранить ключ в диспетчере учётных данных Windows")
    document = commands.add_parser("document", help="Показать признаки и даты одного документа")
    document.add_argument("client_id")
    document.add_argument("document_id")
    registry = commands.add_parser("documents", help="Прочитать страницу реестра по юрлицу")
    registry.add_argument("client_id")
    registry.add_argument("legal_entity_id")
    registry.add_argument("--limit", default=10, type=int)
    registry.add_argument("--offset", default=0, type=int)
    registry.add_argument("--status", choices=STATUSES)
    args = parser.parse_args()

    try:
        api = Hrlink(args.host)
        if args.command == "set-token":
            if sys.platform != "win32" or not sys.stdin.isatty():
                raise HrlinkError("set-token требует интерактивного терминала Windows.")
            token = getpass("Токен HRlink: ").strip()
            if not token or not token.isascii() or not token.isprintable() or " " in token:
                raise HrlinkError("Проверьте формат токена.")
            try:
                credential_store().set_password("hrlink-toolkit", api.host, token)
            except Exception:
                raise HrlinkError("Не удалось сохранить ключ в диспетчере учётных данных Windows.") from None
            print("Ключ сохранён. Используйте команду check для проверки.")
            return 0
        if args.command == "check":
            result = api.check_connection()
        elif args.command == "document":
            result = api.document(args.client_id, args.document_id)
        else:
            result = api.documents(args.client_id, args.legal_entity_id, args.limit, args.offset, args.status)
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 0
    except HrlinkError as error:
        print(str(error), file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        return 130

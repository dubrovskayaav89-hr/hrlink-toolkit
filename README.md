# HRlink Toolkit

Версия 0.1.0. Навык для Codex, локальный MCP-сервер (подключение инструментов к Codex) и CLI (командная строка) для чтения из официального API HRlink (программного интерфейса). Возможности: проверка ключа и доступных пространств, признаки и даты подписания одного документа, страница реестра по юрлицу и статусу. Выходные данные ограничены идентификаторами, датами и признаками документа.

## Установка в Windows

Нужны Python 3.11+, Git и Codex. Строки выполняются в PowerShell. Подставьте адрес своего кабинета вместо `company.hr-link.ru`.

```powershell
git clone --branch v0.1.0 https://github.com/dubrovskayaav89-hr/hrlink-toolkit.git
Set-Location hrlink-toolkit
.\install.ps1 -TenantHost company.hr-link.ru
```

Скрипт ставит из текущей копии пакет в отдельное окружение Python, копирует навык и регистрирует сервер `hrlink` в Codex. Он выводит полный путь к `hrlink.exe`. После регистрации начните новый сеанс Codex. Навык можно вызвать как `$hrlink-toolkit`.

Выпустите [пользовательский токен HRlink](https://docs.myhrlink.ru/public/access/user-api-token/) под своей учётной записью. Используйте интерактивный терминал и путь к `hrlink.exe`, выведенный установщиком.

```powershell
$hrlink = "$env:USERPROFILE\.codex\tools\hrlink-toolkit\0.1.0\Scripts\hrlink.exe"
& $hrlink --host company.hr-link.ru set-token
& $hrlink --host company.hr-link.ru check
& $hrlink --host company.hr-link.ru document CLIENT_UUID DOCUMENT_UUID
& $hrlink --host company.hr-link.ru documents CLIENT_UUID LEGAL_ENTITY_UUID --status IN_PROCESS --limit 10 --offset 0
```

`set-token` скрывает ввод и хранит ключ в диспетчере учётных данных Windows с привязкой к домену. Для другого домена сохраните отдельный ключ. Чтобы удалить сохранённый ключ, найдите запись `hrlink-toolkit` с нужным доменом в диспетчере. На других системах установите пакет через `pip install .` в отдельном окружении и передайте ключ через переменную окружения `HRLINK_USER_API_TOKEN` процессу инструмента. Используйте только один домен для такого процесса. `HRLINK_HOST` задаёт домен по умолчанию. MCP запускается командой `hrlink-mcp --host company.hr-link.ru`.

## Обучение и проверка

- [Материалы HRlink и практическое упражнение](skills/hrlink-toolkit/references/learning.md).
- `python -m unittest discover -s tests -v` из окружения с установленным пакетом проверяет командную строку, обмен с MCP-сервером и обработку ответов без доступа к рабочему кабинету.

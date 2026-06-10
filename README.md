# МебельОрг, вариант V5

Django-приложение для демоэкзамена: авторизация по ролям, список товаров, CRUD товаров и заказов, импорт исходных данных.

## Запуск на новом компьютере

Нужен Python 3.12+.

Самый короткий вариант на Windows:

```powershell
.\run.ps1
```

или двойной клик по `run.bat`.

Ручной запуск:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe mebelorg_app\manage.py migrate
.\.venv\Scripts\python.exe mebelorg_app\manage.py load_import_data
.\.venv\Scripts\python.exe mebelorg_app\manage.py runserver 127.0.0.1:8000
```

Открыть приложение: `http://127.0.0.1:8000/`.

## Данные входа

Пользователи и пароли загружаются из `mebelorg_app\data\import\user_import.xlsx`.

Примеры после импорта:

- администратор: `94d5ous@gmail.com` / `uzWC67`
- менеджер: `ptec8ym@yahoo.com` / `LdNyos`
- клиент: `yzls62@outlook.com` / `JlFRCZ`

## Проверка

```powershell
.\.venv\Scripts\python.exe mebelorg_app\manage.py check
.\.venv\Scripts\python.exe mebelorg_app\manage.py test store
```

## Артефакты

- SQL-дамп: `mebelorg_app\docs\database_dump.sql`
- SQL-схема: `mebelorg_app\docs\database_schema.sql`
- ER-диаграмма: `mebelorg_app\docs\erd.pdf`
- Блок-схема: `mebelorg_app\docs\algorithm.pdf`
- Скриншоты: `mebelorg_app\docs\screenshots.docx`

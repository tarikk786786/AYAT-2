# AYAT — Personal Intelligence

**Super Genius Edition | Made by Tarik (Tarik Islam)**

Independent native Windows build from scratch (`PySide6`, Python 3.12 x64, `uv`).

## Architecture & Directory Layout

- `src/ayat/__main__.py`: Entry point (`python -m ayat` and packaged launcher), per-user single-instance lock.
- `src/ayat/core/`: Authoritative `controller.py`, typed `contracts.py`, `policy.py`, and SQLite WAL persistence (`store.py`).
- `src/ayat/tasks/`: Durable task scheduler and deterministic command parser (`Set a timer for N seconds`, cancel, recovery).
- `src/ayat/ui/`: Native PySide6 `MainWindow` with single event bridge, command dock, and task view.
- `configs/`: Default settings schema (`settings_defaults.json`).
- `packaging/`: PyInstaller spec (`AYAT.spec`) for `dist/AYAT/AYAT.exe`.
- `tests/`: Unit and integration tests (`pytest`, `pytest-qt`).

## Setup & Testing

```powershell
uv sync --group dev --python 3.12
uv run python -c "import ayat, PySide6"
uv run python -m pytest -q
uv run python -m ayat
```

## Windows Packaging

```powershell
uv run pyinstaller --clean --noconfirm packaging/AYAT.spec
.\dist\AYAT\AYAT.exe
```

## Runtime Data

User data is stored separately from bundled resources under `%LOCALAPPDATA%\AYAT\Independent`.

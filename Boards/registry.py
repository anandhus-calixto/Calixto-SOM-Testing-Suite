"""
Boards/registry.py
Auto-discovers every board package under Boards/models/ and builds the BOARDS
catalog used by the board-select screen and the test page.

A board package is any sub-folder of Boards/models/ (no leading underscore)
whose __init__.py exposes a BOARD dict. No central list to edit - drop in a
folder and it shows up.
"""
import importlib
import pkgutil

from Boards import models


def _load_boards():
    found = []
    for mod in pkgutil.iter_modules(models.__path__):
        if not mod.ispkg or mod.name.startswith("_"):
            continue
        pkg = importlib.import_module(f"{models.__name__}.{mod.name}")
        board = getattr(pkg, "BOARD", None)
        if board is None:
            print(f"Warning: board package '{mod.name}' has no BOARD dict, skipped")
            continue
        if not board.get("enabled", True):
            continue
        found.append((mod.name, board))
    found.sort(key=lambda kv: (kv[1].get("order", 100), kv[0]))
    return {key: board for key, board in found}


BOARDS = _load_boards()

import ast
from pathlib import Path

def test_dev_diagnostic_commands_require_owner():
    src = Path("bot/cogs/admin/developer.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    # find DevPlatformCog methods
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "DevPlatformCog":
            for item in node.body:
                if isinstance(item, ast.AsyncFunctionDef) and item.name.startswith("dev_"):
                    dumped = ast.dump(item)
                    has_gate = ("is_bot_owner" in dumped) or ("is_owner" in dumped and "config" in dumped)
                    assert has_gate, f"{item.name} missing owner gate"
    # ensure module command in OwnerModuleCog also gated
    assert "is_bot_owner" in src

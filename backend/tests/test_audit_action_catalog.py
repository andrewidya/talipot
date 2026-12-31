import ast
import re
from pathlib import Path

ACTION_PATTERN = re.compile(
    r"(?:acl_label|api_key|auth|authorization|bootstrap|chunk|collection|"
    r"document|invite|member|password|search|workspace)\.[a-z_]+(?:\.[a-z_]+)?"
)


def _backend_action_catalog(project_root: Path) -> set[str]:
    actions: set[str] = set()
    source_root = project_root / "backend" / "talipot"

    for source_file in source_root.rglob("*.py"):
        source = source_file.read_text()
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                for keyword in node.keywords:
                    if keyword.arg == "action":
                        actions.update(
                            string.value
                            for string in ast.walk(keyword.value)
                            if isinstance(string, ast.Constant)
                            and isinstance(string.value, str)
                            and ACTION_PATTERN.fullmatch(string.value)
                        )
            if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == "action"
                for target in node.targets
            ):
                actions.update(
                    string.value
                    for string in ast.walk(node.value)
                    if isinstance(string, ast.Constant)
                    and isinstance(string.value, str)
                    and ACTION_PATTERN.fullmatch(string.value)
                )
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if any(
                isinstance(decorator, ast.Call)
                and isinstance(decorator.func, ast.Attribute)
                and isinstance(decorator.func.value, ast.Name)
                and decorator.func.value.id == "mcp"
                and decorator.func.attr == "tool"
                for decorator in node.decorator_list
            ):
                actions.add(f"mcp.{node.name}")

    actions.update({"document.retry", "document.reindex"})
    return actions


def _frontend_action_catalog(project_root: Path) -> set[str]:
    source_file = (
        project_root
        / "frontend"
        / "src"
        / "features"
        / "audit"
        / "audit-filter-options.ts"
    )
    source = source_file.read_text()
    action_block = source.split("AUDIT_ACTION_OPTIONS = [", 1)[1].split(
        "] as const", 1
    )[0]
    return set(re.findall(r'"([^"]+)"', action_block))


def test_frontend_audit_action_catalog_matches_backend_taxonomy() -> None:
    project_root = Path(__file__).resolve().parents[2]

    assert _frontend_action_catalog(project_root) == _backend_action_catalog(
        project_root
    )

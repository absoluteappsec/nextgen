"""List supported route declarations in explicitly selected Python files."""

import argparse
import ast
import io
import json
import tokenize
from pathlib import Path

MAX_BYTES = 512 * 1024
DJANGO_ROUTES = {"django.urls.path", "django.urls.re_path"}
FLASK_METHODS = {"delete", "get", "patch", "post", "put"}


def dotted(node):
    """Resolve the spelling of a plain name or attribute chain."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        return ".".join([node.id, *reversed(parts)])
    return None


def argument(call, index, keyword):
    if len(call.args) > index:
        return call.args[index]
    return next((item.value for item in call.keywords if item.arg == keyword), None)


def literal_text(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def import_names(tree):
    names = {}
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            for item in node.names:
                names[item.asname or item.name] = f"{node.module}.{item.name}"
        elif isinstance(node, ast.Import):
            for item in node.names:
                key = item.asname or item.name.split(".")[0]
                names[key] = item.name if item.asname else key
    return names


def qualified(node, imports):
    name = dotted(node)
    if name is None:
        return None
    head, separator, tail = name.partition(".")
    return imports.get(head, head) + separator + tail


def flask_methods(decorator, name):
    if name != "route":
        return [name.upper()]
    methods = next((kw.value for kw in decorator.keywords if kw.arg == "methods"), None)
    if methods is None:
        return None if any(kw.arg is None for kw in decorator.keywords) else ["GET"]
    if isinstance(methods, (ast.List, ast.Tuple)) and all(literal_text(item) for item in methods.elts):
        return [literal_text(item).upper() for item in methods.elts]
    return None


def extract_routes(tree):
    imports = import_names(tree)
    flask_receivers = {
        node.targets[0].id
        for node in tree.body
        if isinstance(node, ast.Assign) and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name) and isinstance(node.value, ast.Call)
        and qualified(node.value.func, imports) in {"flask.Flask", "flask.Blueprint"}
    }
    routes = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and qualified(node.func, imports) in DJANGO_ROUTES:
            route = literal_text(argument(node, 0, "route"))
            if route is not None:
                routes.append({
                    "framework": "Django", "line": node.lineno, "route": route,
                    "methods": None, "handler": dotted(argument(node, 1, "view")),
                })
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for decorator in node.decorator_list:
                if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute):
                    continue
                name = decorator.func.attr
                if dotted(decorator.func.value) not in flask_receivers or name not in FLASK_METHODS | {"route"}:
                    continue
                route = literal_text(argument(decorator, 0, "rule"))
                if route is not None:
                    routes.append({
                        "framework": "Flask", "line": decorator.lineno, "route": route,
                        "methods": flask_methods(decorator, name), "handler": node.name,
                    })
    return sorted(routes, key=lambda route: route["line"])


def inspect_files(paths):
    files = []
    for path in paths:
        result = {"file": str(path), "routes": []}
        files.append(result)
        if path.suffix != ".py":
            result.update(status="unsupported", error="Only .py files are supported")
            continue
        try:
            if not path.is_file():
                raise ValueError("Expected a regular source file")
            with path.open("rb") as source:
                data = source.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise ValueError("Source file exceeds 512 KiB")
            encoding, _ = tokenize.detect_encoding(io.BytesIO(data).readline)
            tree = ast.parse(data.decode(encoding), filename=str(path))
            routes = extract_routes(tree)
        except (OSError, ValueError, SyntaxError, RecursionError, LookupError) as exc:
            result.update(status="error", error=f"{type(exc).__name__}: {exc}")
        else:
            result.update(status="parsed", routes=routes)
    return {"files": files}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path, help="Local source files to inspect")
    result = inspect_files(parser.parse_args(argv).files)
    print(json.dumps(result, indent=2))
    return 0 if all(item["status"] == "parsed" for item in result["files"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())

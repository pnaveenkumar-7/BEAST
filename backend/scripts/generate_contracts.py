"""Export the frozen API contract and generate shared client models."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from app.main import app

ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = ROOT / "contracts" / "openapi.json"
ROUTES_PATH = ROOT / "contracts" / "client_routes.json"
TYPESCRIPT_PATH = ROOT / "clients" / "shared" / "typescript" / "src" / "generated" / "api.ts"
KOTLIN_PATH = (
    ROOT
    / "clients"
    / "shared"
    / "kotlin"
    / "src"
    / "main"
    / "kotlin"
    / "beast"
    / "generated"
    / "ApiModels.kt"
)
HTTP_METHODS = ("get", "post", "put", "patch", "delete")
GENERATED_NOTICE = (
    "Generated from contracts/openapi.json by scripts.generate_contracts. Do not edit."
)


def build_schema() -> dict[str, Any]:
    return app.openapi()


def contract_text(schema: dict[str, Any]) -> str:
    return json.dumps(schema, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def routes(schema: dict[str, Any]) -> list[str]:
    return sorted(
        f"{method.upper()} {path}"
        for path, operations in schema["paths"].items()
        for method in operations
        if method in HTTP_METHODS
    )


def routes_text(schema: dict[str, Any]) -> str:
    return json.dumps(routes(schema), indent=2, ensure_ascii=False) + "\n"


def _ref_name(schema: dict[str, Any]) -> str | None:
    ref = schema.get("$ref")
    if isinstance(ref, str):
        return ref.rsplit("/", 1)[-1]
    return None


def _items_schema(schema: dict[str, Any]) -> dict[str, Any]:
    items = schema.get("items")
    return items if isinstance(items, dict) else {}


def _ts_type(schema: dict[str, Any]) -> str:
    ref = _ref_name(schema)
    if ref:
        return ref
    if isinstance(schema.get("enum"), list):
        return " | ".join(json.dumps(value) for value in schema["enum"])
    if isinstance(schema.get("anyOf"), list):
        parts = dict.fromkeys(_ts_type(item) for item in schema["anyOf"])
        return " | ".join(parts)
    kind = schema.get("type")
    if kind == "array":
        return f"Array<{_ts_type(_items_schema(schema))}>"
    if kind == "string":
        return "string"
    if kind in {"integer", "number"}:
        return "number"
    if kind == "boolean":
        return "boolean"
    if kind == "null":
        return "null"
    return "unknown"


def _kotlin_type(schema: dict[str, Any]) -> str:
    ref = _ref_name(schema)
    if ref:
        return ref
    if isinstance(schema.get("enum"), list):
        return "String"
    if isinstance(schema.get("anyOf"), list):
        parts = [_kotlin_type(item) for item in schema["anyOf"]]
        non_null = list(dict.fromkeys(part for part in parts if part != "null"))
        if len(non_null) == 1:
            base = non_null[0]
            return base if base.endswith("?") else f"{base}?"
        return "Any?"
    kind = schema.get("type")
    if kind == "array":
        return f"List<{_kotlin_type(_items_schema(schema))}>"
    if kind == "string":
        return "String"
    if kind == "integer":
        return "Int"
    if kind == "number":
        return "Double"
    if kind == "boolean":
        return "Boolean"
    if kind == "null":
        return "null"
    return "Any?"


def _kotlin_enum_entry(value: Any) -> str:
    text = str(value)
    if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", text):
        return text
    return f"`{text}`"


def typescript_text(schema: dict[str, Any]) -> str:
    components = schema["components"]["schemas"]
    lines = [f"// {GENERATED_NOTICE}", ""]
    for name in sorted(components):
        body = components[name]
        if isinstance(body.get("enum"), list) and body.get("type") != "object":
            values = " | ".join(json.dumps(value) for value in body["enum"])
            lines.append(f"export type {name} = {values};")
            continue
        lines.append(f"export interface {name} {{")
        required = set(body.get("required", []))
        properties = body.get("properties", {})
        for field in sorted(properties):
            definition = properties[field]
            marker = "" if field in required else "?"
            lines.append(f"  {field}{marker}: {_ts_type(definition)};")
        lines.append("}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def kotlin_text(schema: dict[str, Any]) -> str:
    components = schema["components"]["schemas"]
    lines = [
        f"// {GENERATED_NOTICE}",
        "package beast.generated",
        "",
    ]
    for name in sorted(components):
        body = components[name]
        if isinstance(body.get("enum"), list) and body.get("type") != "object":
            entries = ", ".join(_kotlin_enum_entry(value) for value in body["enum"])
            lines.append(f"enum class {name} {{ {entries} }}")
            lines.append("")
            continue
        lines.append(f"data class {name}(")
        required = set(body.get("required", []))
        properties = body.get("properties", {})
        for field in sorted(properties):
            definition = properties[field]
            type_name = _kotlin_type(definition)
            optional = field not in required
            if optional and not type_name.endswith("?"):
                type_name += "?"
            default = " = null" if optional else ""
            lines.append(f"  val {field}: {type_name}{default},")
        lines.append(")")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_files(schema: dict[str, Any]) -> list[Path]:
    outputs = {
        CONTRACT_PATH: contract_text(schema),
        ROUTES_PATH: routes_text(schema),
        TYPESCRIPT_PATH: typescript_text(schema),
        KOTLIN_PATH: kotlin_text(schema),
    }
    for path, content in outputs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
    return list(outputs)


def main() -> None:
    for path in write_files(build_schema()):
        print(path.relative_to(ROOT).as_posix())


if __name__ == "__main__":
    main()

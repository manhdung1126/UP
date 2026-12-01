"""Read-only static comparison; creates an app/engine without connecting to PostgreSQL."""

import argparse
import asyncio
import json
from pathlib import Path
import secrets
import sys

from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException
from starlette.requests import Request

from app.common import Problem
from app.main import create_app

METHODS = {"get", "post", "put", "patch", "delete", "head", "options", "trace"}
PLANNED = {
    ("post", f"/week-plans/{{id}}:{action}")
    for action in ("accept", "import", "reject")
}
ROOT = Path(__file__).resolve().parents[1]


def resolve(value, document):
    while isinstance(value, dict) and "$ref" in value:
        pointer = value["$ref"]
        if not pointer.startswith("#/"):
            raise ValueError(f"Bundle still contains external reference: {pointer}")
        target = document
        for segment in pointer[2:].split("/"):
            target = target[segment.replace("~1", "/").replace("~0", "~")]
        value = {**target, **{k: v for k, v in value.items() if k != "$ref"}}
    return value


def merge(left, right):
    result = {**left, **right}
    if "properties" in left or "properties" in right:
        result["properties"] = {
            **left.get("properties", {}),
            **right.get("properties", {}),
        }
    if "required" in left or "required" in right:
        result["required"] = sorted(
            set(left.get("required", [])) | set(right.get("required", []))
        )
    return result


def variants(schema, document):
    schema = resolve(schema, document)
    if not isinstance(schema, dict):
        return [{}]
    schema = dict(schema)
    groups = schema.pop("allOf", None)
    union = schema.pop("oneOf", schema.pop("anyOf", None))
    result = [schema]
    if union:
        result = [
            merge(base, branch)
            for base in result
            for item in union
            for branch in variants(item, document)
        ]
    if groups:
        for group in groups:
            result = [
                merge(base, branch)
                for base in result
                for branch in variants(group, document)
            ]
    return result


def types(schema):
    value = schema.get("type")
    result = set(value if isinstance(value, list) else [value] if value else [])
    if not result and ("properties" in schema or "additionalProperties" in schema):
        result.add("object")
    if not result and "items" in schema:
        result.add("array")
    if schema.get("nullable"):
        result.add("null")
    return result


def compatible_types(expected, actual, direction):
    if not expected or not actual:
        return True
    # JSON integer is a subtype of number. Requests accept contract inputs;
    # responses must stay within the documented output types.
    allowed, offered = (
        (actual, expected) if direction == "request" else (expected, actual)
    )
    return all(
        t in allowed or (t == "integer" and "number" in allowed) for t in offered
    )


def compare_schema(expected, actual, contract, runtime, where, direction, depth=0):
    if depth > 20:
        return [f"{where}: schema nesting exceeds comparison limit"]
    expected_variants, actual_variants = (
        variants(expected, contract),
        variants(actual, runtime),
    )
    # Normalize OAS3 nullable and Pydantic anyOf:null before matching branches.
    expected_null = any("null" in types(s) for s in expected_variants)
    actual_null = any("null" in types(s) for s in actual_variants)
    errors = []
    if direction == "response" and actual_null and not expected_null:
        errors.append(f"{where}: runtime may return null; contract does not allow null")
    if direction == "request" and expected_null and not actual_null:
        errors.append(f"{where}: contract allows null; runtime schema does not")
    expected_variants = [s for s in expected_variants if types(s) != {"null"}]
    actual_variants = [s for s in actual_variants if types(s) != {"null"}]
    checks = expected_variants if direction == "request" else actual_variants
    choices = actual_variants if direction == "request" else expected_variants
    for branch in checks:
        candidates = []
        for other in choices:
            e, a = (branch, other) if direction == "request" else (other, branch)
            candidates.append(
                compare_branch(e, a, contract, runtime, where, direction, depth)
            )
        errors.extend(
            min(candidates, key=len)
            if candidates
            else [f"{where}: no matching non-null schema"]
        )
    return list(dict.fromkeys(errors))


def compare_branch(expected, actual, contract, runtime, where, direction, depth):
    errors = []
    et, at = types(expected) - {"null"}, types(actual) - {"null"}
    if not compatible_types(et, at, direction):
        return [f"{where}: type contract={sorted(et)}, runtime={sorted(at)}"]
    if (
        expected.get("format") in {"uuid", "date", "date-time"}
        and actual.get("format") != expected["format"]
    ):
        errors.append(
            f"{where}: format contract={expected['format']}, runtime={actual.get('format')}"
        )
    if "enum" in expected and "enum" in actual:
        ee, ae = set(expected["enum"]), set(actual["enum"])
        if ee != ae if direction == "request" else not ae <= ee:
            errors.append(
                f"{where}: enum contract={expected['enum']}, runtime={actual['enum']}"
            )
    elif "enum" in expected and "const" in actual:
        if actual["const"] not in expected["enum"]:
            errors.append(
                f"{where}: runtime const {actual['const']!r} is outside contract enum"
            )
    elif "enum" in expected:
        errors.append(f"{where}: runtime schema does not constrain documented enum")
    ep, ap = expected.get("properties", {}), actual.get("properties", {})
    if ep:
        if direction == "request":
            ep = {
                k: v for k, v in ep.items() if not resolve(v, contract).get("readOnly")
            }
        missing, extra = set(ep) - set(ap), set(ap) - set(ep)
        if missing and (
            direction == "request" or missing & set(expected.get("required", []))
        ):
            errors.append(f"{where}: runtime missing properties {sorted(missing)}")
        if extra and direction == "request":
            errors.append(
                f"{where}: runtime has undocumented request properties {sorted(extra)}"
            )
        er, ar = (
            set(expected.get("required", [])) & set(ep),
            set(actual.get("required", [])),
        )
        # FastAPI includes response defaults unless exclude_defaults/exclude_unset is enabled.
        if direction == "response":
            ar |= {k for k, v in ap.items() if "default" in resolve(v, runtime)}
        if direction == "request" and er != ar:
            errors.append(
                f"{where}: required contract={sorted(er)}, runtime={sorted(ar)}"
            )
        if direction == "response" and not er <= ar:
            errors.append(
                f"{where}: runtime does not require contract fields {sorted(er - ar)}"
            )
        for name in sorted(set(ep) & set(ap)):
            errors.extend(
                compare_schema(
                    ep[name],
                    ap[name],
                    contract,
                    runtime,
                    f"{where}.{name}",
                    direction,
                    depth + 1,
                )
            )
    if "items" in expected:
        if "items" not in actual:
            errors.append(f"{where}: runtime array has no item schema")
        else:
            errors.extend(
                compare_schema(
                    expected["items"],
                    actual["items"],
                    contract,
                    runtime,
                    where + "[]",
                    direction,
                    depth + 1,
                )
            )
    return errors


def operations(document, prefix=""):
    return {
        (method, path.removeprefix(prefix)): operation
        for path, item in document["paths"].items()
        for method, operation in item.items()
        if method in METHODS
    }


def parameters(document, path, operation):
    return {
        (p["in"], p["name"].lower() if p["in"] == "header" else p["name"]): p
        for raw in document["paths"][path].get("parameters", [])
        + operation.get("parameters", [])
        for p in [resolve(raw, document)]
    }


def problem_handlers(app):
    request = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/api/v1/check",
            "headers": [],
            "query_string": b"",
            "server": ("test", 80),
            "scheme": "http",
        }
    )
    cases = [
        (Problem, Problem(401, "Invalid test token"), 401),
        (HTTPException, HTTPException(404, "Not found"), 404),
        (
            RequestValidationError,
            RequestValidationError(
                [
                    {
                        "loc": ("body", "title"),
                        "msg": "Field required",
                        "type": "missing",
                        "input": {},
                    }
                ]
            ),
            422,
        ),
    ]
    errors = []
    for error_type, value, status in cases:
        result = app.exception_handlers[error_type](request, value)
        if hasattr(result, "__await__"):
            result = asyncio.run(result)
        body = json.loads(result.body)
        if (
            result.status_code != status
            or result.media_type != "application/problem+json"
        ):
            errors.append(f"Problem handler {status}: wrong status/media type")
        if not {"type", "title", "status"} <= set(body) or body.get("status") != status:
            errors.append(
                f"Problem handler {status}: missing/mismatched RFC Problem fields"
            )
        if status == 422 and not body.get("errors"):
            errors.append("Problem handler 422: field errors missing")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--contract", type=Path, default=ROOT / "api/openapi.bundle.json"
    )
    args = parser.parse_args()
    contract = json.loads(args.contract.read_text())
    app = create_app(
        "postgresql+psycopg://contract_check:unused@127.0.0.1:1/unused",
        secrets.token_urlsafe(48),
    )
    try:
        runtime = app.openapi()
        expected, actual = operations(contract), operations(runtime, "/api/v1")
        marked = {
            key
            for key, value in expected.items()
            if value.get("x-implementation-status") == "planned"
        }
        errors, notes = [], []
        if len(expected) != 32 or marked != PLANNED:
            errors.append(
                f"Contract: expected 32 operations and planned={sorted(PLANNED)}, got {len(expected)}, {sorted(marked)}"
            )
        wanted = set(expected) - PLANNED
        if set(actual) != wanted:
            errors.append(
                f"Operations: missing={sorted(wanted - set(actual))}, extra={sorted(set(actual) - wanted)}"
            )
        for key in sorted(wanted & set(actual)):
            method, path = key
            e, a = expected[key], actual[key]
            where = f"{method.upper()} {path}"
            expected_security = e.get("security", contract.get("security", []))
            actual_security = a.get("security", runtime.get("security", []))
            if expected_security != actual_security:
                errors.append(f"{where}: bearer security requirement differs")
            if e["operationId"] != a.get("operationId"):
                errors.append(
                    f"{where}: operationId {a.get('operationId')} != {e['operationId']}"
                )
            ep = parameters(contract, path, e)
            ap = parameters(runtime, "/api/v1" + path, a)
            for param, expected_param in ep.items():
                if param not in ap:
                    if param[0] == "header":
                        notes.append(
                            f"{where}: {expected_param['name']} validated through Request; not modeled as a parameter"
                        )
                    else:
                        errors.append(f"{where}: missing parameter {param}")
                    continue
                actual_param = ap[param]
                if bool(expected_param.get("required")) != bool(
                    actual_param.get("required")
                ):
                    errors.append(f"{where} {param}: required flag differs")
                errors.extend(
                    compare_schema(
                        expected_param.get("schema", {}),
                        actual_param.get("schema", {}),
                        contract,
                        runtime,
                        f"{where} {param}",
                        "request",
                    )
                )
            for param in set(ap) - set(ep):
                errors.append(f"{where}: undocumented parameter {param}")
            ec = e.get("requestBody", {}).get("content", {}).get("application/json")
            ac = a.get("requestBody", {}).get("content", {}).get("application/json")
            if bool(ec) != bool(ac):
                errors.append(f"{where}: JSON request body presence differs")
            elif ec:
                if bool(e["requestBody"].get("required")) != bool(
                    a["requestBody"].get("required")
                ):
                    errors.append(f"{where}: request body required flag differs")
                errors.extend(
                    compare_schema(
                        ec["schema"],
                        ac["schema"],
                        contract,
                        runtime,
                        where + " body",
                        "request",
                    )
                )
            for status, expected_response in e["responses"].items():
                actual_response = a["responses"].get(status)
                if not actual_response:
                    errors.append(f"{where}: runtime schema missing response {status}")
                    continue
                expected_response = resolve(expected_response, contract)
                if status.startswith("2"):
                    es = (
                        expected_response.get("content", {})
                        .get("application/json", {})
                        .get("schema")
                    )
                    rs = (
                        actual_response.get("content", {})
                        .get("application/json", {})
                        .get("schema")
                    )
                    if bool(es) != bool(rs):
                        errors.append(
                            f"{where} {status}: JSON response schema presence differs"
                        )
                    elif es:
                        errors.extend(
                            compare_schema(
                                es,
                                rs,
                                contract,
                                runtime,
                                f"{where} {status}",
                                "response",
                            )
                        )
                elif "application/problem+json" in expected_response.get("content", {}):
                    ps = (
                        actual_response.get("content", {})
                        .get("application/problem+json", {})
                        .get("schema")
                    )
                    if not ps or "status" not in resolve(ps, runtime).get(
                        "properties", {}
                    ):
                        errors.append(
                            f"{where} {status}: runtime error is not modeled as Problem Details"
                        )
        errors.extend(problem_handlers(app))
        notes.append(
            "Response defaults treated as present (FastAPI default serialization); UUID/date formats checked, email/password annotations require code review."
        )
        errors = list(dict.fromkeys(errors))
        print(
            f"Contract: {len(expected)} operations; planned: {len(marked)}; runtime: {len(actual)} operations."
        )
        print(
            "Checked operation IDs, body properties/required/types/nullability, modeled parameters, success response shapes, Problem handlers."
        )
        for message in errors:
            print("DIFF:", message)
        for message in list(dict.fromkeys(notes)):
            print("NOTE:", message)
        print(
            "Limit: numeric/string bounds and patterns, email/password annotations, If-Match enforcement and business validators need runtime tests."
        )
        print(
            f"{len(errors)} difference(s). No PostgreSQL connection, network request or database mutation performed."
        )
        return bool(errors)
    finally:
        app.state.engine.dispose()


if __name__ == "__main__":
    sys.exit(main())

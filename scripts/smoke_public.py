#!/usr/bin/env python3
"""CodeGuardian AI public/local smoke test (stdlib only, zero dependencies).

Runs the real user journey against any base URL (local uvicorn or a deployed
public instance):

  health -> register -> paste scan -> poll to terminal -> findings -> functions
  -> first function graph -> JSON report -> HTML report -> analytics -> model card

Usage:
    python scripts/smoke_public.py --base-url http://127.0.0.1:7860
    python scripts/smoke_public.py --base-url https://<public-host> --timeout 180

Exit code 0 only when every check passes. No secrets are stored; a unique
throwaway account is registered per run.
"""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

VULNERABLE_PYTHON = """import subprocess

def run_command(user_input):
    # Deliberately vulnerable fixture used by the smoke test.
    return subprocess.call(user_input, shell=True)

def weak_hash(value):
    import hashlib
    return hashlib.md5(value.encode()).hexdigest()

PASSWORD = "hardcoded-smoke-secret"
"""

TERMINAL_STATUSES = {"completed", "partial", "failed"}


class SmokeError(RuntimeError):
    """A smoke check failed."""


class Client:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.cookies = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cookies)
        )

    def request(
        self,
        method: str,
        path: str,
        *,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
        timeout: float = 30.0,
    ) -> tuple[int, dict[str, str], bytes]:
        url = f"{self.base_url}{path}"
        req = urllib.request.Request(url, data=body, method=method)
        for key, value in (headers or {}).items():
            req.add_header(key, value)
        try:
            with self.opener.open(req, timeout=timeout) as response:
                return (
                    response.status,
                    {k.lower(): v for k, v in response.headers.items()},
                    response.read(),
                )
        except urllib.error.HTTPError as exc:
            return (
                exc.code,
                {k.lower(): v for k, v in exc.headers.items()},
                exc.read(),
            )
        except urllib.error.URLError as exc:
            raise SmokeError(f"{method} {path} failed: {exc.reason}") from exc

    def json(
        self, method: str, path: str, *, payload: Any | None = None, timeout: float = 30.0
    ) -> tuple[int, Any, dict[str, str]]:
        body = None
        headers: dict[str, str] = {"Accept": "application/json"}
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        status, resp_headers, raw = self.request(
            method, path, body=body, headers=headers, timeout=timeout
        )
        try:
            data = json.loads(raw.decode("utf-8")) if raw else None
        except (UnicodeDecodeError, json.JSONDecodeError):
            data = raw[:300].decode("utf-8", errors="replace")
        return status, data, resp_headers

    def multipart(
        self,
        path: str,
        fields: list[tuple[str, str]],
        *,
        files: list[tuple[str, str, bytes]] | None = None,
        timeout: float = 60.0,
    ) -> tuple[int, Any, dict[str, str]]:
        boundary = f"----cg-smoke-{uuid.uuid4().hex}"
        chunks: list[bytes] = []
        for name, value in fields:
            chunks.append(
                (
                    f"--{boundary}\r\n"
                    f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                    f"{value}\r\n"
                ).encode("utf-8")
            )
        for field_name, filename, content in files or []:
            chunks.append(
                (
                    f"--{boundary}\r\n"
                    f'Content-Disposition: form-data; name="{field_name}"; '
                    f'filename="{filename}"\r\n'
                    "Content-Type: application/octet-stream\r\n\r\n"
                ).encode("utf-8")
                + content
                + b"\r\n"
            )
        chunks.append(f"--{boundary}--\r\n".encode("utf-8"))
        body = b"".join(chunks)
        status, resp_headers, raw = self.request(
            "POST",
            path,
            body=body,
            headers={
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "Accept": "application/json",
            },
            timeout=timeout,
        )
        try:
            data = json.loads(raw.decode("utf-8")) if raw else None
        except (UnicodeDecodeError, json.JSONDecodeError):
            data = raw[:300].decode("utf-8", errors="replace")
        return status, data, resp_headers


def check(condition: bool, message: str) -> None:
    if not condition:
        raise SmokeError(message)


def run(
    base_url: str,
    timeout: float,
    poll_interval: float,
    fixture_dir: Any | None = None,
) -> dict[str, Any]:
    client = Client(base_url)
    result: dict[str, Any] = {"base_url": base_url, "checks": {}}

    # 1. Health.
    started = time.perf_counter()
    status, health, _ = client.json("GET", "/api/v1/health")
    result["health_ms"] = round((time.perf_counter() - started) * 1000, 1)
    check(status == 200, f"health returned HTTP {status}: {health}")
    check(health.get("status") == "ok", f"health status is not ok: {health}")
    result["health"] = health
    result["checks"]["health"] = "ok"

    # 2. Unknown API path must be JSON 404, never SPA HTML.
    status, unknown, headers = client.json("GET", "/api/v1/does-not-exist")
    check(status == 404, f"unknown API path returned HTTP {status}")
    check(
        "application/json" in headers.get("content-type", ""),
        f"unknown API path returned {headers.get('content-type')!r}",
    )
    check(
        isinstance(unknown, dict) and unknown.get("error", {}).get("code") == "NOT_FOUND",
        f"unknown API path envelope mismatch: {unknown}",
    )
    result["checks"]["unknown_api_is_json_404"] = "ok"

    # 3. Register a unique throwaway account (sets the session cookie).
    suffix = uuid.uuid4().hex[:12]
    email = f"smoke-{suffix}@example.com"
    password = f"SmokePass!{suffix}"
    status, registered, headers = client.json(
        "POST",
        "/api/v1/auth/register",
        payload={"email": email, "display_name": "Smoke Test", "password": password},
    )
    check(status in (200, 201), f"register returned HTTP {status}: {registered}")
    check(
        "httponly" in headers.get("set-cookie", "").lower(),
        "session cookie is not HttpOnly",
    )
    result["checks"]["register"] = "ok"

    # 4. Submit a paste scan (multipart only).
    status, accepted, _ = client.multipart(
        "/api/v1/scans",
        [
            ("mode", "paste"),
            ("filename", "smoke_vulnerable.py"),
            ("content", VULNERABLE_PYTHON),
        ],
    )
    check(status == 202, f"POST /scans returned HTTP {status}: {accepted}")
    scan_id = accepted.get("id")
    check(bool(scan_id), f"scan id missing from response: {accepted}")
    result["scan_id"] = scan_id

    # 5. Poll to terminal.
    scan_started = time.perf_counter()
    deadline = scan_started + timeout
    detail: Any = None
    while time.perf_counter() < deadline:
        status, detail, _ = client.json("GET", f"/api/v1/scans/{scan_id}")
        check(status == 200, f"GET scan returned HTTP {status}: {detail}")
        if detail.get("status") in TERMINAL_STATUSES:
            break
        time.sleep(poll_interval)
    else:
        raise SmokeError(f"scan {scan_id} did not reach a terminal status in {timeout}s")
    result["scan_seconds"] = round(time.perf_counter() - scan_started, 2)
    check(
        detail.get("status") in ("completed", "partial"),
        f"scan terminal status is {detail.get('status')!r}: {detail.get('summary')}",
    )
    result["scan_status"] = detail.get("status")
    result["scan_stage"] = detail.get("stage")
    result["summary"] = detail.get("summary")
    result["checks"]["scan_terminal"] = "ok"

    # 6. Findings.
    status, findings, _ = client.json("GET", f"/api/v1/scans/{scan_id}/findings?limit=20")
    check(status == 200, f"findings returned HTTP {status}: {findings}")
    check(findings.get("total", 0) > 0, "scan produced no findings")
    sources = sorted({item.get("source") for item in findings.get("items", [])})
    check("bandit" in sources, f"expected Bandit findings, got sources {sources}")
    result["findings_total"] = findings["total"]
    result["findings_sources_on_first_page"] = sources
    result["checks"]["findings"] = "ok"

    # 7. Functions and the first function's graph.
    status, functions, _ = client.json("GET", f"/api/v1/scans/{scan_id}/functions?limit=100")
    check(status == 200, f"functions returned HTTP {status}: {functions}")
    result["functions_total"] = functions.get("total", 0)
    result["checks"]["functions"] = "ok"
    items = functions.get("items", [])
    if items:
        first = items[0]
        status, graph, _ = client.json(
            "GET", f"/api/v1/scans/{scan_id}/functions/{first['id']}/graph"
        )
        check(status == 200, f"graph returned HTTP {status}: {graph}")
        check(
            len(graph.get("graph", {}).get("nodes", [])) > 0,
            "graph has no nodes",
        )
        result["graph_first_function"] = first.get("function_name")
        result["graph_nodes"] = len(graph["graph"]["nodes"])
        result["graph_edges"] = len(graph["graph"]["edges"])
        result["checks"]["graph"] = "ok"

    # 8. JSON report.
    status, report, headers = client.json("GET", f"/api/v1/scans/{scan_id}/report?format=json")
    check(status == 200, f"report JSON returned HTTP {status}: {report}")
    check(report.get("scan", {}).get("id") == scan_id, "report scan id mismatch")
    check(
        "demonstration" in json.dumps(report.get("methodology", {})).lower(),
        "report methodology statement does not disclose the model caveat",
    )
    result["report_json_version"] = report.get("report_version")
    result["checks"]["report_json"] = "ok"

    # 9. HTML report (self-contained, escaped).
    status, html_headers, raw_html = client.request(
        "GET", f"/api/v1/scans/{scan_id}/report?format=html"
    )
    check(status == 200, f"report HTML returned HTTP {status}")
    check("text/html" in html_headers.get("content-type", ""), "report HTML content-type")
    html = raw_html.decode("utf-8", errors="replace")
    check(scan_id in html, "report HTML does not contain the scan id")
    check("<script" not in html.lower(), "report HTML contains a script tag")
    result["report_html_bytes"] = len(raw_html)
    result["checks"]["report_html"] = "ok"

    # 10. Analytics summary (user-scoped).
    status, analytics, _ = client.json("GET", "/api/v1/analytics/summary")
    check(status == 200, f"analytics returned HTTP {status}: {analytics}")
    check(analytics.get("scans_total", 0) >= 1, "analytics did not count the scan")
    result["checks"]["analytics"] = "ok"

    # 11. Model card.
    status, card, _ = client.json("GET", "/api/v1/meta/model-card")
    check(status == 200, f"model card returned HTTP {status}: {card}")
    check(card.get("available") is True, f"model card unavailable: {card}")
    result["model_version"] = card.get("model_card", {}).get("model_version")
    result["checks"]["model_card"] = "ok"

    # 12. Optional files-mode scan of a fixture directory (C/C++ pipeline).
    if fixture_dir is not None:
        files = sorted(path for path in fixture_dir.iterdir() if path.is_file())
        check(bool(files), f"fixture directory is empty: {fixture_dir}")
        uploads = [( "files", path.name, path.read_bytes()) for path in files[:20]]
        status, accepted, _ = client.multipart(
            "/api/v1/scans", [("mode", "files")], files=uploads
        )
        check(status == 202, f"files POST /scans returned HTTP {status}: {accepted}")
        files_scan_id = accepted.get("id")
        result["files_scan_id"] = files_scan_id
        files_started = time.perf_counter()
        deadline = files_started + timeout
        files_detail: Any = None
        while time.perf_counter() < deadline:
            status, files_detail, _ = client.json("GET", f"/api/v1/scans/{files_scan_id}")
            check(status == 200, f"GET files scan returned HTTP {status}: {files_detail}")
            if files_detail.get("status") in TERMINAL_STATUSES:
                break
            time.sleep(poll_interval)
        else:
            raise SmokeError(f"files scan {files_scan_id} did not finish in {timeout}s")
        result["files_scan_seconds"] = round(time.perf_counter() - files_started, 2)
        check(
            files_detail.get("status") in ("completed", "partial"),
            f"files scan terminal status is {files_detail.get('status')!r}",
        )
        result["files_scan_status"] = files_detail.get("status")
        result["files_scan_summary"] = files_detail.get("summary")
        status, functions, _ = client.json(
            "GET", f"/api/v1/scans/{files_scan_id}/functions?limit=100"
        )
        check(status == 200, f"files functions returned HTTP {status}")
        result["files_functions_total"] = functions.get("total", 0)
        check(functions.get("total", 0) > 0, "files scan produced no C/C++ functions")
        result["checks"]["files_scan"] = "ok"

    result["ok"] = True
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base-url",
        default="http://127.0.0.1:7860",
        help="Base URL of the running app (default: http://127.0.0.1:7860)",
    )
    parser.add_argument("--timeout", type=float, default=120.0, help="Scan wait timeout (s)")
    parser.add_argument("--poll-interval", type=float, default=1.0, help="Poll interval (s)")
    parser.add_argument(
        "--fixture-dir",
        default=None,
        help="Optional directory of source files for an additional files-mode scan "
        "(e.g. fixtures/sample-project)",
    )
    args = parser.parse_args(argv)

    try:
        result = run(
            args.base_url.rstrip("/"),
            args.timeout,
            args.poll_interval,
            Path(args.fixture_dir) if args.fixture_dir else None,
        )
    except SmokeError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

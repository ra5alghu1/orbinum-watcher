#!/usr/bin/env python3
"""Read-only, opt-in JSON-RPC connectivity diagnostics."""
import argparse
import json
import math
import time
import urllib.request
from urllib.parse import urlsplit

METHOD = "chain_getHeader"
MAX_REPLY = 1024 * 1024


def decode_height(raw):
    if not isinstance(raw, (str, bytes)) or len(raw) > MAX_REPLY:
        raise ValueError("invalid response size or type")
    reply = json.loads(raw)
    if not isinstance(reply, dict) or reply.get("jsonrpc") != "2.0" or type(reply.get("id")) is not int or reply["id"] != 1:
        raise ValueError("invalid JSON-RPC envelope")
    if "error" in reply:
        raise ValueError("JSON-RPC error")
    header = reply.get("result")
    number = header.get("number") if isinstance(header, dict) else None
    if not isinstance(number, str) or not number.startswith("0x"):
        raise ValueError("missing header number")
    height = int(number, 16)
    if height < 0:
        raise ValueError("negative block height")
    return height


def request_header(url, timeout):
    payload = json.dumps({"jsonrpc": "2.0", "id": 1, "method": METHOD, "params": []})
    scheme = urlsplit(url).scheme
    if scheme in ("http", "https"):
        req = urllib.request.Request(url, data=payload.encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return decode_height(response.read(MAX_REPLY + 1))
    if scheme in ("ws", "wss"):
        import websocket  # Optional: pip install websocket-client
        conn = websocket.create_connection(url, timeout=timeout)
        try:
            conn.send(payload)
            return decode_height(conn.recv())
        finally:
            conn.close(timeout=0)
    raise ValueError("unsupported URL scheme")


def probe(url, timeout=5):
    start = time.monotonic()
    try:
        height = request_header(url, timeout)
        result = {"ok": True, "height": height}
    except ImportError:
        result = {"ok": False, "error": "missing_websocket_client"}
    except Exception as exc:
        # Never print exception text or URL: endpoints can contain credentials.
        result = {"ok": False, "error": type(exc).__name__}
    result["latency_ms"] = round((time.monotonic() - start) * 1000)
    return result


def classify(first, second):
    if not first["ok"] or not second["ok"]:
        return "rpc_unreachable_or_invalid"
    if second["height"] < first["height"]:
        return "height_regressed"
    if second["height"] == first["height"]:
        return "no_observed_progress"
    return "progressing"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--http", help="HTTP(S) JSON-RPC endpoint")
    parser.add_argument("--ws", help="WS(S) JSON-RPC endpoint")
    parser.add_argument("--interval", type=float, default=30)
    parser.add_argument("--timeout", type=float, default=5)
    args = parser.parse_args()
    if not args.http and not args.ws:
        parser.error("provide --http or --ws")
    if not all(math.isfinite(v) and v > 0 for v in (args.interval, args.timeout)):
        parser.error("interval and timeout must be finite and positive")
    endpoints = {}
    for label, url, schemes in (("http", args.http, ("http", "https")), ("ws", args.ws, ("ws", "wss"))):
        if url:
            parsed = urlsplit(url)
            if parsed.scheme not in schemes or not parsed.hostname:
                parser.error("invalid endpoint scheme or host")
            endpoints[label] = url
    first = {label: probe(url, args.timeout) for label, url in endpoints.items()}
    time.sleep(args.interval)
    second = {label: probe(url, args.timeout) for label, url in endpoints.items()}
    report = {label: {"first": first[label], "second": second[label],
                      "status": classify(first[label], second[label])} for label in endpoints}
    print(json.dumps(report, indent=2))
    return 0 if all(item["status"] == "progressing" for item in report.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())

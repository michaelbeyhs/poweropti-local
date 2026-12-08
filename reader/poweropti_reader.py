#!/usr/bin/env python3
"""Local reader for a powerfox poweropti.

Polls the meter's local JSON-RPC API (read-only: only `getConfig`), logs each
new reading to a daily CSV file, and can serve the latest reading as JSON on a
local HTTP port (e.g. for a Home Assistant REST sensor).

Standard library only. Python 3.8+.

    python3 poweropti_reader.py                      # finds powerfox.local via mDNS
    python3 poweropti_reader.py --host <meter-ip> --serve 8099 --quiet
"""
import argparse
import base64
import csv
import datetime as dt
import http.server
import json
import os
import signal
import socket
import sys
import threading
import time
import urllib.error
import urllib.request

# Firmware 2.0.2.x registers the live-data keys with reversed names.
KEY_FULL = "atad_tsetal"     # "latest_data": JSON frames with OBIS codes
KEY_COMPACT = "tnerruc"      # "current": "? unixtime power 1.8.0 1.8.1 1.8.2 2.8.0"

OBIS = {
    "0100100700ff": "power_w",      # 16.7.0 instantaneous power
    "0100010700ff": "power_w",      # 1.7.0 (some meters)
    "0100010800ff": "import_wh",    # 1.8.0 total import
    "0100010801ff": "import_t1_wh", # 1.8.1 tariff 1
    "0100010802ff": "import_t2_wh", # 1.8.2 tariff 2
    "0100020800ff": "export_wh",    # 2.8.0 total export
}
FIELDS = ["time", "unix", "power_w", "import_wh", "import_t1_wh", "import_t2_wh", "export_wh"]


class Meter:
    def __init__(self, host, timeout=5.0):
        self.host = host
        self.timeout = timeout
        self._ip = None

    @property
    def url(self):
        # Resolve once, IPv4 only: on macOS an mDNS name like powerfox.local
        # otherwise waits ~5 s for an IPv6 answer on every request.
        if self._ip is None:
            self._ip = socket.getaddrinfo(self.host, 80, socket.AF_INET, socket.SOCK_STREAM)[0][4][0]
        return f"http://{self._ip}/rpc"

    def get_config(self, key):
        try:
            return self._get_config(key)
        except (urllib.error.URLError, OSError):
            self._ip = None  # re-resolve next time, the IP may have changed
            raise

    def _get_config(self, key):
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "getConfig",
                           "params": {"key": key}}).encode()
        req = urllib.request.Request(self.url, data=body, method="POST", headers={
            "Content-Type": "application/json", "Connection": "close"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                reply = json.load(r)
        except urllib.error.HTTPError as e:
            reply = json.loads(e.read() or b"{}")
        if "result" not in reply:
            raise RuntimeError(f"{key}: {reply.get('error')}")
        return base64.b64decode(reply["result"]).decode()

    def read(self):
        """Return one reading as a dict, or None if the meter has no data yet."""
        raw = self.get_config(KEY_FULL)
        if raw.strip():
            return parse_full(raw)
        raw = self.get_config(KEY_COMPACT)
        return parse_compact(raw) if raw.strip() else None


def parse_full(raw):
    frames = json.loads(raw)
    out = {}
    for fr in frames:
        if "t" in fr:
            out["unix"] = max(out.get("unix", 0), int(fr["t"]))
        if fr.get("m"):
            out["meter"] = fr["m"]
        for item in fr.get("d", []):
            name = OBIS.get(item.get("o", "").lower())
            if name:
                out[name] = int(item["v"])
    return out if "unix" in out else None


def parse_compact(raw):
    f = raw.split()
    if len(f) < 7:
        return None
    return {"unix": int(f[1]), "power_w": int(f[2]), "import_wh": int(f[3]),
            "import_t1_wh": int(f[4]), "import_t2_wh": int(f[5]), "export_wh": int(f[6])}


class CsvLog:
    def __init__(self, directory):
        self.dir = directory
        os.makedirs(directory, exist_ok=True)
        self.day = None
        self.fh = None
        self.writer = None

    def write(self, rec):
        day = rec["time"][:10]
        if day != self.day:
            self.close()
            path = os.path.join(self.dir, f"poweropti-{day}.csv")
            new = not os.path.exists(path)
            self.fh = open(path, "a", newline="")
            self.writer = csv.DictWriter(self.fh, fieldnames=FIELDS, extrasaction="ignore")
            if new:
                self.writer.writeheader()
            self.day = day
        self.writer.writerow(rec)
        self.fh.flush()

    def close(self):
        if self.fh:
            self.fh.close()
            self.fh = None


class State:
    def __init__(self):
        self.lock = threading.Lock()
        self.latest = None
        self.last_error = None
        self.last_ok = None


def serve(state, port, bind):
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.rstrip("/") not in ("", "/latest"):
                self.send_error(404)
                return
            with state.lock:
                body = {"reading": state.latest, "last_ok": state.last_ok,
                        "last_error": state.last_error}
            data = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    httpd = http.server.ThreadingHTTPServer((bind, port), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def main():
    ap = argparse.ArgumentParser(description="Read live values from a poweropti over the LAN (read-only).")
    ap.add_argument("--host", default=os.environ.get("POWEROPTI_HOST", "powerfox.local"),
                    help="meter IP or hostname (env POWEROPTI_HOST)")
    ap.add_argument("--interval", type=float, default=1.0, help="poll interval in seconds (default 1)")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"),
                    help="directory for daily CSV files")
    ap.add_argument("--no-csv", action="store_true", help="don't write CSV files")
    ap.add_argument("--serve", type=int, metavar="PORT", help="serve the latest reading as JSON on this port")
    ap.add_argument("--bind", default="127.0.0.1", help="address for --serve (default 127.0.0.1)")
    ap.add_argument("--once", action="store_true", help="print one reading as JSON and exit")
    ap.add_argument("--quiet", action="store_true", help="don't print each reading")
    args = ap.parse_args()

    meter = Meter(args.host)
    if args.once:
        print(json.dumps(meter.read(), indent=2))
        return

    state = State()
    log = None if args.no_csv else CsvLog(args.out)
    httpd = serve(state, args.serve, args.bind) if args.serve else None
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *a: stop.set())

    last_unix = None
    backoff = args.interval
    print(f"Reading {args.host} every {args.interval}s"
          + ("" if args.no_csv else f", logging to {args.out}")
          + (f", serving http://{args.bind}:{args.serve}/latest" if httpd else ""), file=sys.stderr)
    try:
        while not stop.is_set():
            try:
                r = meter.read()
                backoff = args.interval
                now = dt.datetime.now().astimezone().isoformat(timespec="seconds")
                with state.lock:
                    state.last_ok = now
                    state.last_error = None
                if r and r["unix"] != last_unix:
                    last_unix = r["unix"]
                    r["time"] = dt.datetime.fromtimestamp(r["unix"]).astimezone().isoformat(timespec="seconds")
                    with state.lock:
                        state.latest = r
                    if log:
                        log.write(r)
                    if not args.quiet:
                        print(f"{r['time']}  {r.get('power_w', '?'):>6} W  "
                              f"import {r.get('import_wh', 0) / 1000:,.3f} kWh  "
                              f"export {r.get('export_wh', 0) / 1000:,.3f} kWh", flush=True)
            except Exception as e:  # network hiccup, meter rebooting, ...
                with state.lock:
                    state.last_error = f"{type(e).__name__}: {e}"
                print(f"read failed: {e} (retry in {backoff:.0f}s)", file=sys.stderr)
                stop.wait(backoff)
                backoff = min(backoff * 2, 60)
                continue
            stop.wait(args.interval)
    except KeyboardInterrupt:
        pass
    finally:
        if log:
            log.close()
        if httpd:
            httpd.shutdown()


if __name__ == "__main__":
    main()

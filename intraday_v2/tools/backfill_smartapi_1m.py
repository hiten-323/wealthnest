#!/usr/bin/env python3
"""Read-only Angel One SmartAPI 1-minute NSE backfill. Resumable. Never logs secrets."""
from __future__ import annotations

import csv
import datetime as dt
import gzip
import hashlib
import hmac
import json
import os
import struct
import sys
import time
import urllib.error
import urllib.request
import base64

ROOT = "/workspace/wealthnest-data"
OUT = f"{ROOT}/smartapi_1m"
CH = f"{OUT}/chunks"
SCRIP = f"{ROOT}/scrip_master.json"
SCRIP_URL = "https://margincalculator.angelbroking.com/OpenAPI_File/files/OpenAPIScripMaster.json"
BASE = "https://apiconnect.angelone.in"
STOCKS = (
    "RELIANCE TCS HDFCBANK ICICIBANK INFY SBIN BHARTIARTL ITC LT "
    "AXISBANK KOTAKBANK BAJFINANCE MARUTI SUNPHARMA TATASTEEL"
).split()
START = dt.datetime(2015, 1, 1, 9, 15)
END = dt.datetime(2026, 12, 2, 15, 30)
CHUNK_DAYS = 25
SLEEP = float(os.environ.get("SLEEP", "0.5"))
DONE_TS = "2026-12-02T15:2"

os.makedirs(CH, exist_ok=True)

# ---------------------------------------------------------------------------
# Auth (credentials only from env / chmod-600 secret file; never printed)
# ---------------------------------------------------------------------------

def totp() -> str:
    s = open("/home/box/.secrets/angelone_totp").read().strip().replace(" ", "").upper()
    s += "=" * (-len(s) % 8)
    key = base64.b32decode(s)
    digest = hmac.new(key, struct.pack(">Q", int(time.time() // 30)), hashlib.sha1).digest()
    off = digest[-1] & 15
    return "%06d" % ((struct.unpack(">I", digest[off:off + 4])[0] & 0x7FFFFFFF) % 10**6)


def _headers(jwt: str | None = None) -> dict:
    h = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "X-UserType": "USER",
        "X-SourceID": "WEB",
        "X-ClientLocalIP": "192.168.1.10",
        "X-ClientPublicIP": "106.51.1.1",
        "X-MACAddress": "00:00:00:00:00:00",
        "X-PrivateKey": os.environ["ANGELONE_API_KEY"],
        "User-Agent": "Mozilla/5.0",
    }
    if jwt:
        h["Authorization"] = "Bearer " + jwt
    return h


def post(path: str, body: dict, jwt: str | None = None):
    req = urllib.request.Request(
        BASE + path, json.dumps(body).encode(), _headers(jwt), method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            return exc.code, json.loads(raw)
        except Exception:
            return exc.code, {}
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0, {}


_jwt = None


def login(retries: int = 10) -> None:
    global _jwt
    last = None
    for attempt in range(retries):
        # Wait for a fresh TOTP window on later attempts
        if attempt:
            time.sleep(min(90, 8 * (attempt + 1)))
        st, body = post(
            "/rest/auth/angelbroking/user/v1/loginByPassword",
            {
                "clientcode": os.environ["ANGELONE_CLIENT_ID"],
                "password": os.environ["ANGELONE_MPIN"],
                "totp": totp(),
            },
        )
        if body.get("status") and body.get("data"):
            _jwt = body["data"]["jwtToken"]
            return
        last = (st, body.get("errorcode"), body.get("message"))
        print(f"login failed: {st} {body.get('errorcode')} {body.get('message')}", flush=True)
    raise RuntimeError(f"login failed after {retries} attempts: {last}")


# ---------------------------------------------------------------------------
# Historical candles (read-only)
# ---------------------------------------------------------------------------

def candles(token: str, exch: str, frm: dt.datetime, to: dt.datetime) -> list:
    body = {
        "exchange": exch,
        "symboltoken": token,
        "interval": "ONE_MINUTE",
        "fromdate": frm.strftime("%Y-%m-%d %H:%M"),
        "todate": to.strftime("%Y-%m-%d %H:%M"),
    }
    for attempt in range(40):
        time.sleep(SLEEP)
        st, resp = post("/rest/secure/angelbroking/historical/v1/getCandleData", body, _jwt)
        msg = str(resp.get("message") or "")
        ec = str(resp.get("errorcode") or "")
        low = msg.lower()
        if resp.get("status") is True:
            return resp.get("data") or []
        rate_limited = (
            st == 429
            or ec in ("AB1004", "AB1021")
            or "rate" in low
            or "too many" in low
            or "access denied" in low
        )
        if rate_limited:
            time.sleep(min(120, 5 * (2 ** min(attempt, 5))))
            continue
        expired = st in (401, 403) or ec in ("AG8001", "AG8002", "AB8050", "AB8051") or (
            "token" in low and "too many" not in low
        )
        if expired or st == 0:
            try:
                login()
            except RuntimeError:
                time.sleep(min(120, 10 * (attempt + 1)))
            continue
        if st >= 500 or not resp:
            time.sleep(min(120, 2 ** min(attempt, 6)))
            continue
        raise RuntimeError(f"api error st={st} ec={ec} msg={msg[:80]}")
    raise RuntimeError("retries exhausted")


# ---------------------------------------------------------------------------
# Scrip master / targets
# ---------------------------------------------------------------------------

def load_scrip() -> list:
    if not os.path.exists(SCRIP):
        req = urllib.request.Request(SCRIP_URL, headers={"User-Agent": "Mozilla/5.0"})
        data = urllib.request.urlopen(req, timeout=300).read()
        tmp = SCRIP + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, SCRIP)
    with open(SCRIP) as fh:
        return json.load(fh)


def targets() -> list[tuple[str, str, str]]:
    sm = load_scrip()
    out = [("NIFTY 50", "99926000", "NSE")]
    for symbol in STOCKS:
        matches = [x for x in sm if x["exch_seg"] == "NSE" and x["symbol"] == symbol + "-EQ"]
        if len(matches) != 1:
            raise RuntimeError(f"expected 1 NSE {symbol}-EQ token, got {len(matches)}")
        out.append((symbol, matches[0]["token"], "NSE"))
    return out


def manifest_path(name: str) -> str:
    return os.path.join(OUT, "manifest.json." + name.replace(" ", "_"))


def is_done(name: str) -> bool:
    path = manifest_path(name)
    if not os.path.exists(path):
        return False
    try:
        rec = json.load(open(path)).get(name) or {}
        return bool(rec.get("latest_ts") and rec["latest_ts"] >= DONE_TS)
    except Exception:
        return False


def write_symbol_manifest(rec: dict) -> None:
    path = manifest_path(rec["symbol"])
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        json.dump({rec["symbol"]: rec}, fh, indent=1)
        fh.write("\n")
    os.replace(tmp, path)


def write_combined_manifest() -> dict:
    combined = {}
    for name, token, _ex in targets():
        path = manifest_path(name)
        if os.path.exists(path):
            combined.update(json.load(open(path)))
    dest = os.path.join(OUT, "manifest.json")
    tmp = dest + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(combined, fh, indent=1)
        fh.write("\n")
    os.replace(tmp, dest)
    return combined


# ---------------------------------------------------------------------------
# Backfill
# ---------------------------------------------------------------------------

def fetch_symbol(name: str, token: str, exch: str, start: dt.datetime) -> dict:
    folder = os.path.join(CH, name.replace(" ", "_"))
    os.makedirs(folder, exist_ok=True)
    cur = start
    fetched = 0
    while cur < END:
        to = min(cur + dt.timedelta(days=CHUNK_DAYS), END)
        fn = os.path.join(folder, f"{cur:%Y%m%d}.csv.gz")
        if not os.path.exists(fn):
            rows = candles(token, exch, cur, to)
            tmp = fn + ".tmp"
            with gzip.open(tmp, "wt", newline="") as fh:
                writer = csv.writer(fh)
                for row in rows:
                    writer.writerow(row)
            os.replace(tmp, fn)
            fetched += 1
            if fetched % 10 == 0 or to >= END:
                print(f"  {name} chunk {cur:%Y-%m-%d} -> {to:%Y-%m-%d} rows={len(rows)}", flush=True)
        cur = to + dt.timedelta(minutes=1)

    seen: dict[str, list] = {}
    for fn in sorted(os.listdir(folder)):
        if not fn.endswith(".csv.gz"):
            continue
        with gzip.open(os.path.join(folder, fn), "rt") as fh:
            for row in csv.reader(fh):
                if row and row[0] and row[0] != "timestamp":
                    seen[row[0]] = row[:6]
    keys = sorted(seen)
    out_path = os.path.join(OUT, name.replace(" ", "_") + ".csv.gz")
    tmp = out_path + ".tmp"
    with gzip.open(tmp, "wt", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["timestamp", "open", "high", "low", "close", "volume"])
        for key in keys:
            writer.writerow(seen[key])
    os.replace(tmp, out_path)
    rec = {
        "symbol": name,
        "token": token,
        "earliest_ts": keys[0] if keys else None,
        "latest_ts": keys[-1] if keys else None,
        "row_count": len(keys),
        "file": os.path.basename(out_path),
        "file_size_bytes": os.path.getsize(out_path),
    }
    write_symbol_manifest(rec)
    return rec


def probe() -> None:
    login()
    names = targets()
    sample = [names[0], names[1]]
    dates = [
        "2014-12-01",
        "2015-01-01",
        "2016-01-01",
        "2016-10-03",
        "2017-01-02",
        "2022-01-03",
        "2026-11-01",
    ]
    for name, token, exch in sample:
        for day in dates:
            frm = dt.datetime.fromisoformat(day).replace(hour=9, minute=15)
            to = frm + dt.timedelta(days=10, hours=6, minutes=15)
            rows = candles(token, exch, frm, to)
            first = rows[0][0] if rows else None
            print(name, day, len(rows), first, flush=True)


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    start = dt.datetime.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else START
    if cmd == "probe":
        probe()
        return
    if cmd == "manifest":
        man = write_combined_manifest()
        print(f"wrote combined manifest with {len(man)} symbols", flush=True)
        return

    wanted = targets()
    only = os.environ.get("SYMS")
    if only:
        allow = set(only.split(","))
        wanted = [t for t in wanted if t[0] in allow]

    pending = [(n, t, e) for n, t, e in wanted if not is_done(n)]
    skipped = [n for n, _, _ in wanted if is_done(n)]
    for name in skipped:
        print(f"skip {name}", flush=True)
    if not pending:
        write_combined_manifest()
        print("all requested symbols already complete", flush=True)
        return

    login()
    for name, token, exch in pending:
        t0 = time.time()
        rec = fetch_symbol(name, token, exch, start)
        print(
            name,
            rec["row_count"],
            rec["earliest_ts"],
            rec["latest_ts"],
            f"{time.time() - t0:.0f}s",
            flush=True,
        )
    write_combined_manifest()


if __name__ == "__main__":
    main()

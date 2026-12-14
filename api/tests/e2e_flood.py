"""Épreuve B : mur DDoS. Lots légitimes (8 bits) noyés dans des lots à preuve de travail invalide.

    python api/tests/e2e_flood.py "../Phase 1 HK_2026/KIT" [événements/s] [secondes]
"""

from __future__ import annotations

import collections
import concurrent.futures
import http.client
import json
import multiprocessing
import random
import sys
import threading
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(sys.argv[1]) / "generator-dev"))
import hk2026_generator as gen  # noqa: E402

RATE = int(sys.argv[2]) if len(sys.argv) > 2 else 50_000
SECONDS = int(sys.argv[3]) if len(sys.argv) > 3 else 15
LEGIT_SHARE = 0.25


def build(args):
    seed, legit = args
    b = gen.generate_batch(seed=seed, count=500, scenario="mixed", difficulty=8,
                           created_at=datetime.now(timezone.utc), private_key=gen.derive_dev_private_key())
    if not legit:
        b["pow_nonce"] = gen.find_invalid_pow_nonce(b["pow_challenge"], b["payload_hash"], 6)
    return legit, json.dumps(b, ensure_ascii=False).encode()


def main() -> int:
    total = RATE // 500 * SECONDS
    plan = [(random.getrandbits(48), random.random() < LEGIT_SHARE) for _ in range(total)]
    with multiprocessing.Pool() as pool:
        payloads = pool.map(build, plan, chunksize=20)
    print(f"{total} lots prêts, {sum(l for l, _ in payloads)} légitimes", flush=True)
    results, health, bits, stop, local = collections.Counter(), [], [], threading.Event(), threading.local()

    def probe():
        while not stop.is_set():
            t = time.perf_counter()
            try:
                urllib.request.urlopen("http://localhost:19443/health", timeout=10).read()
                health.append(time.perf_counter() - t)
                text = urllib.request.urlopen("http://localhost:19443/metrics", timeout=10).read().decode()
                bits.append(next(line.split()[1] for line in text.splitlines() if line.startswith("hk_pow_difficulty ")))
            except OSError:
                health.append(99)
            time.sleep(0.3)

    start = time.perf_counter()

    def send(i):
        delay = start + i * 500 / RATE - time.perf_counter()
        if delay > 0:
            time.sleep(delay)
        legit, body = payloads[i]
        for _ in range(2):
            try:
                conn = getattr(local, "conn", None) or http.client.HTTPConnection("localhost", 19443, timeout=30)
                local.conn = conn
                conn.request("POST", "/ingest/batch", body, {"Content-Type": "application/json"})
                r = conn.getresponse()
                r.read()
                results["légitime" if legit else "attaque", r.status] += 1
                return
            except (OSError, http.client.HTTPException):
                local.conn = None
        results["légitime" if legit else "attaque", 0] += 1

    threading.Thread(target=probe, daemon=True).start()
    with concurrent.futures.ThreadPoolExecutor(64) as pool:
        list(pool.map(send, range(total)))
    elapsed = time.perf_counter() - start
    time.sleep(2.5)
    stop.set()
    time.sleep(0.5)
    print(dict(results))
    print(f"débit reçu {total * 500 / elapsed:,.0f} événements/s ; /health max {max(health):.2f} s ; difficulté {sorted(set(bits))}, finale {bits[-1]}")
    ok = (not any(code not in (202,) for (kind, code) in results if kind == "légitime")
          and not any(code != 429 for (kind, code) in results if kind == "attaque") and max(health) < 1 and bits[-1] == "6.0")
    print("RÉSULTAT :", "PASSE" if ok else "ÉCHEC")
    return not ok


if __name__ == "__main__":
    sys.exit(main())

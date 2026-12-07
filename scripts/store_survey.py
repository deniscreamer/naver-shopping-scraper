"""Sequential, resumable store-homepage surveys through the local API (2026-12-05).

Reads a locally saved Sheet inventory, reuses recorded surveys, and saves each new homepage and category tree.
No category/PDP crawl, Shopify writes, or assortment analysis. The delay is measured after each store finishes;
its deadline survives a restart. External sites remain explicitly pending for a separate browser read.
"""
import argparse
import fcntl
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import requests

from naver_api_client import ApiError, NaverApiClient
from naver_types import StoreMenuCategory
from shop_files import append_line, write_atomic


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def save(path: Path, value) -> None:
    write_atomic(str(path), json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def home_url(url: str) -> str | None:
    p = urlsplit(url)
    bits = p.path.strip("/").split("/")
    if p.scheme != "https" or p.netloc not in {"smartstore.naver.com", "brand.naver.com"} or not bits[0]:
        return None
    return f"https://{p.netloc}/{bits[0]}"


def flatten(nodes: list[StoreMenuCategory]) -> list[dict]:
    rows = []
    for node in nodes:
        rows.append({k: v for k, v in node.items() if k != "children"})
        rows.extend(flatten(node.get("children") or []))
    return rows


class SurveySession(requests.Session):
    """The paced batch does not use the client's fast HTTP-502 retry loop."""

    def request(self, method, url, *args, **kwargs):
        response = super().request(method, url, *args, **kwargs)
        if response.status_code == 502:
            try:
                body = response.json()
            except ValueError:
                body = {"error": response.text[:200]}
            raise ApiError(502, body.get("error"), path=urlsplit(url).path)
        return response


def idle_job() -> None:
    # Read only; the batch never imports job.py or changes the existing shop/job state.
    import subprocess
    result = subprocess.run([sys.executable, str(Path(__file__).with_name("job.py")), "status", "--json"],
                            capture_output=True, text=True, check=True)
    state = json.loads(result.stdout)
    if state.get("running"):
        raise RuntimeError("a Shopify collection job is running; store survey not started")


def wait_until(deadline: float, sleep=time.sleep, clock=time.time) -> None:
    while (left := deadline - clock()) > 0:
        sleep(min(left, 30))


def run(plan: dict, out: Path, api: NaverApiClient, delay: float = 150,
        clock=time.time, sleep=time.sleep, check_idle=idle_job) -> dict:
    if not 120 <= delay <= 180:
        raise ValueError("store delay must be between 120 and 180 seconds")
    out.mkdir(parents=True, exist_ok=True)
    state_path = out / "state.json"
    if state_path.exists():
        state = json.loads(state_path.read_text())
        if state["entries"] != plan["entries"]:
            raise ValueError("inventory differs from this run; use its original plan or a new output directory")
    else:
        state = {"scope": "homepage_products_and_category_taxonomy", "started_at": now(),
                 "sheet": plan["sheet"], "entries": plan["entries"], "results": [],
                 "next_allowed_at": 0, "status": "running"}
        save(out / "plan.json", plan)
    finished = {r["n"] for r in state["results"]}
    state["status"] = "running"
    state.pop("stop", None)
    save(state_path, state)
    for entry in state["entries"]:
        if entry["n"] in finished:
            continue
        row = dict(entry, started_at=now())
        target = home_url(entry["entry_url"])
        existing = entry.get("existing")
        if existing:
            recorded = json.loads(Path(existing).read_text())
            if home_url(recorded.get("store", {}).get("link", "")) != target:
                raise ValueError(f"existing artifact is another store: {existing}")
            row.update(status="existing", artifact=existing, read_at=recorded.get("read_at"))
        elif target is None:
            row.update(status="external_pending", reason="not a Naver store; requires browser read")
        else:
            wait_until(state["next_allowed_at"], sleep=sleep, clock=clock)
            try:
                check_idle()
                if api.health().get("extension") != "connected":
                    raise RuntimeError("browser extension is not connected")
            except (RuntimeError, requests.RequestException, ApiError) as exc:
                state.update(status="stopped", stop=str(exc))
                save(state_path, state)
                return state
            row["started_at"] = now()
            print(f"READ {entry['n']} {entry['name']} {target}", flush=True)
            try:
                page = api.store_page(target)
                if home_url(page["url"]) != target or "/category/" in urlsplit(page["url"]).path:
                    raise ValueError(f"not the requested homepage: {page['url']}")
                folder = out / "stores" / f"{entry['n']:02d}-{urlsplit(target).path.strip('/')}"
                folder.mkdir(parents=True, exist_ok=True)
                save(folder / "page.json", page)
                save(folder / "categories.json", page["categories"])
                save(folder / "categories-flat.json", flatten(page["categories"]))
                save(folder / "products.json", page["products"])
                write_atomic(str(folder / "store.html"), page["html"])
                row.update(status="collected", artifact=str(folder / "page.json"), read_at=page["read_at"],
                           products=len(page["products"]), top_categories=len(page["categories"]),
                           category_nodes=len(flatten(page["categories"])), final_url=page["url"])
            except ApiError as exc:
                row.update(status="page_unavailable" if exc.status == 404 else "stopped",
                           http_status=exc.status, error=exc.error)
                if exc.status != 404:
                    state.update(status="stopped", stop=str(exc))
            except (requests.RequestException, ValueError) as exc:
                row.update(status="stopped", error=str(exc))
                state.update(status="stopped", stop=str(exc))
            # Persist the cooldown even on a failed visit; a restart must not make a rapid next request.
            state["next_allowed_at"] = clock() + delay
        row["finished_at"] = now()
        state["results"].append(row)
        append_line(str(out / "events.jsonl"), json.dumps(row, ensure_ascii=False))
        save(state_path, state)
        print(f"RESULT {entry['n']} {entry['name']} {row['status']}; "
              f"products={row.get('products')} categories={row.get('category_nodes')}", flush=True)
        if state["status"] == "stopped":
            return state
    state.update(status="naver_done", finished_at=now())
    save(state_path, state)
    return state


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--delay", type=float, default=150)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / "runner.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        lock.write(str(os.getpid()) + "\n")
        lock.flush()
        result = run(json.loads(args.plan.read_text()), args.out,
                     NaverApiClient(session=SurveySession()), delay=args.delay)
    print(json.dumps({"status": result["status"], "rows": len(result["results"]),
                      "out": str(args.out), "stop": result.get("stop")}, ensure_ascii=False), flush=True)
    if result["status"] == "stopped":
        raise SystemExit(1)


if __name__ == "__main__":
    main()

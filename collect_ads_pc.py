"""Daily, on the PC: collect the pastry ads and send them to GitHub.

Facebook shows GitHub's servers only about a third of the ads; a home connection sees them all.
So the PC collects the ads (Windows task "OrchideeAds"), saves them in data/pc_ads/<day>.json and
pushes; the push starts the GitHub job, which reads the shops' prices, uses these ads and
publishes the dashboard. If the PC is off, GitHub still collects the ads itself (partial).

Usage:  python collect_ads_pc.py           collect + send
        python collect_ads_pc.py --no-push collect only (test)
"""
import argparse
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

import yaml

from run_daily import PC_ADS, keep_relevant, scrape_pastry_ads

ROOT = Path(__file__).parent
LOG = ROOT / "data" / "pc_collect.log"
KEEP_DAYS = 14          # older PC files are removed (the ads are in the database by then)
FIELDS = ("library_id", "advertiser", "keyword", "started", "text", "prices", "old_price", "new_price",
          "discounts", "promo_words", "is_pack", "link", "page_url", "landing", "img_src", "is_relevant")


def log(msg):
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def git(*args):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        log(f"  git {' '.join(args)} -> {r.returncode}: {(r.stderr or r.stdout).strip()[:300]}")
    return r.returncode == 0


BOT_FILES = ["docs", "data/run.log", "data/methods.json"]   # produced and published by the GitHub job


def sync():
    """Get GitHub's latest version. The dashboard files are GitHub's: local copies (from a manual
    run on the PC) are dropped so they never block the update; other local edits are kept."""
    git("checkout", "--", *BOT_FILES)
    git("clean", "-fdq", "--", *BOT_FILES)
    return git("pull", "--rebase", "--autostash", "-q", "origin", "main")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-push", action="store_true")
    args = ap.parse_args()
    (ROOT / "data").mkdir(exist_ok=True)
    PC_ADS.mkdir(parents=True, exist_ok=True)
    day = dt.date.today().isoformat()
    log(f"=== PC ad collection {day} ===")

    # latest competitor list and keywords (they may have been edited on GitHub)
    if not args.no_push:
        sync()
    cfg = yaml.safe_load((ROOT / "competitors.yaml").read_text(encoding="utf-8"))

    cards = scrape_pastry_ads(cfg, log)
    keep = keep_relevant(cards, cfg)
    log(f"{len(keep)} pastry ads kept ({len(cards)} seen)")
    if not keep:
        log("nothing kept: Facebook may have blocked the search; nothing sent")
        return 1
    out = PC_ADS / f"{day}.json"
    out.write_text(json.dumps([{k: c.get(k) for k in FIELDS} for c in keep], ensure_ascii=False), encoding="utf-8")

    cutoff = (dt.date.today() - dt.timedelta(days=KEEP_DAYS)).isoformat()
    for old in PC_ADS.glob("*.json"):
        if old.stem < cutoff:
            old.unlink()
    if args.no_push:
        log(f"saved {out.name} (not sent)")
        return 0

    git("add", "-A", str(PC_ADS.relative_to(ROOT)))
    git("commit", "-q", "-m", f"PC ads {day}: {len(keep)} pastry ads")
    for _ in range(3):                      # the GitHub robot may have pushed meanwhile
        sync()
        if git("push", "-q", "origin", "main"):
            log("sent to GitHub: the dashboard updates in about 15 minutes")
            return 0
    log("could not send to GitHub (internet / sign-in?): will retry at the next run")
    return 1


if __name__ == "__main__":
    sys.exit(main())

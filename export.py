"""Build docs/data.js (the data the dashboard page reads) from the database.

Pastry shops each sell their own boxes, so nothing is matched product-to-product:
the page shows who advertises what, and each shop's boxes side by side.
Uses, for every shop, its most recent day of data, so a partial run keeps the other shops.
"""
import datetime as dt
import json
from pathlib import Path

from normalize import clean
from pastry import BOX, box_size, categories, started_date

LATEST = "day = (SELECT MAX(day) FROM {t} t2 WHERE t2.shop = {t}.shop)"


def _now():
    """Tunis time, wherever the script runs (GitHub's servers are on UTC)."""
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo("Africa/Tunis"))
    except Exception:
        return dt.datetime.utcnow() + dt.timedelta(hours=1)


def _ads(con, ref_name, tracked):
    ad_day = con.execute("SELECT MAX(day) FROM ads").fetchone()[0]
    if not ad_day:
        return [], [], None, {}
    today = dt.date.fromisoformat(ad_day)
    first = dict(con.execute("SELECT library_id, MIN(day) FROM ads GROUP BY library_id").fetchall())
    first_run = con.execute("SELECT MIN(day) FROM ads").fetchone()[0]
    cols = ("library_id, advertiser, competitor, started, text, prices, old_price, new_price, discounts, "
            "promo_words, link, page_url, landing, image")
    rows = [dict(r) for r in con.execute(f"SELECT {cols} FROM ads WHERE day=?", (ad_day,))]
    # Facebook never loads exactly the same ads twice (two searches 30 min apart: 279 then 250), so one
    # miss is not proof an ad stopped. An ad missed today but seen at the previous collection stays
    # active; it counts as stopped only once it has missed two collections in a row.
    days = [r[0] for r in con.execute("SELECT DISTINCT day FROM ads WHERE day <= ? ORDER BY day DESC LIMIT 3",
                                      (ad_day,))]
    prev_day = days[1] if len(days) > 1 else None
    before_day = days[2] if len(days) > 2 else None
    prev_count = con.execute("SELECT COUNT(*) FROM ads WHERE day=?", (prev_day,)).fetchone()[0] if prev_day else 0
    partial = bool(prev_count) and len(rows) < 0.8 * prev_count
    seen_today = {r["library_id"] for r in rows}
    if prev_day:
        rows += [dict(r, carried=True) for r in con.execute(f"SELECT {cols} FROM ads WHERE day=?", (prev_day,))
                 if r["library_id"] not in seen_today]
    week_ago = (today - dt.timedelta(days=7)).isoformat()
    ads = []
    for r in rows:
        start = started_date(r["started"])
        seen = first.get(r["library_id"], ad_day)
        ads.append({
            "id": r["library_id"], "advertiser": r["advertiser"], "shop": r["competitor"] or "",
            "own": r["competitor"] == ref_name, "tracked": r["competitor"] in tracked,
            "started": start.isoformat() if start else "", "days": (today - start).days if start else None,
            # new = launched in the last 7 days (its start date); without one, first seen recently
            # (not on the very first collection, when every ad is "first seen")
            "first_seen": seen,
            "new": start.isoformat() >= week_ago if start else (seen > week_ago and seen > first_run),
            "text": r["text"], "prices": r["prices"], "old_price": r["old_price"], "new_price": r["new_price"],
            "discounts": r["discounts"], "promo": r["promo_words"], "categories": categories(r["text"]),
            "link": r["link"], "page_url": r["page_url"], "landing": r["landing"], "image": r["image"],
            "carried": bool(r.get("carried")),
        })
    # stopped = seen two collections ago, missed at the previous one AND today (and today is not partial)
    stopped = []
    if before_day and not partial:
        live = {a["id"] for a in ads}          # today + carried from the previous collection
        for r in con.execute("SELECT library_id, advertiser, competitor, started, text FROM ads WHERE day=?",
                             (before_day,)):
            if r["library_id"] in live:
                continue
            start = started_date(r["started"])
            stopped.append({"id": r["library_id"], "advertiser": r["advertiser"], "shop": r["competitor"] or "",
                            "days": (dt.date.fromisoformat(before_day) - start).days if start else None,
                            "text": (r["text"] or "")[:300], "categories": categories(r["text"])})
    return ads, stopped, ad_day, {"partial": partial, "seen_today": len(seen_today), "seen_before": prev_count}


def _products(con, names):
    rows = [dict(r) for r in con.execute(
        "SELECT shop, name, price, regular_price, discount_pct, in_stock, url, image, day "
        f"FROM products WHERE {LATEST.format(t='products')}")]
    rows = [r for r in rows if r["shop"] in names and r["in_stock"] and r["price"]]
    # previous collection of each shop: new products and price changes
    prev = {}
    for shop in {r["shop"] for r in rows}:
        d = con.execute("SELECT MAX(day) FROM products WHERE shop=? AND day < "
                        "(SELECT MAX(day) FROM products WHERE shop=?)", (shop, shop)).fetchone()[0]
        if d:
            prev[shop] = {r["url"] + "|" + r["name"]: r["price"] for r in
                          con.execute("SELECT url, name, price FROM products WHERE shop=? AND day=?", (shop, d))}
    out = []
    for r in rows:
        pieces, grams = box_size(r["name"])
        old = prev.get(r["shop"], {}).get(r["url"] + "|" + r["name"])
        out.append({
            "shop": r["shop"], "name": r["name"], "price": r["price"], "regular": r["regular_price"],
            "discount": r["discount_pct"], "url": r["url"], "image": r["image"],
            "box": bool(BOX.search(r["name"])), "pieces": pieces, "grams": grams,
            "per_piece": round(r["price"] / pieces, 2) if pieces else None,
            "per_kg": round(r["price"] * 1000 / grams, 1) if grams else None,
            "categories": categories(r["name"]),
            "new": r["shop"] in prev and old is None,
            "was": old if (old is not None and abs(old - r["price"]) > 0.01) else None,
        })
    out.sort(key=lambda p: (p["shop"], -p["price"]))
    return out


def export_site(con, cfg, site: Path):
    site.mkdir(exist_ok=True)
    ref = cfg["reference"]
    comps = cfg["competitors"]
    names = {ref["name"]} | {c["name"] for c in comps}
    ads, stopped, ad_day, ad_check = _ads(con, ref["name"], {c["name"] for c in comps})
    # advertisers the user chose to hide, and ads still attached to a shop removed from the list
    ignored = {clean(a) for a in cfg.get("ignore_advertisers") or []}
    keep = lambda a: clean(a["advertiser"]) not in ignored and (not a["shop"] or a["shop"] in names)
    ads, stopped = [a for a in ads if keep(a)], [a for a in stopped if keep(a)]
    products = _products(con, names)

    shops = []
    for s in [ref] + comps:
        mine = [a for a in ads if a["shop"] == s["name"]]
        prods = [p for p in products if p["shop"] == s["name"]]
        boxes = [p for p in prods if p["box"]]
        shops.append({
            "name": s["name"], "own": s is ref, "url": s.get("url") or "", "fb_name": s.get("fb_name") or "",
            "ads": len(mine), "new_ads": sum(a["new"] for a in mine),
            "longest": max([a["days"] for a in mine if a["days"] is not None], default=None),
            "stopped": sum(1 for a in stopped if a["shop"] == s["name"]),
            "products": len(prods), "boxes": len(boxes),
            "box_from": min([b["price"] for b in boxes], default=None),
            "box_to": max([b["price"] for b in boxes], default=None),
        })

    log = [dict(r) for r in con.execute(
        f"SELECT shop, method, products, in_stock, error, day FROM scrape_log WHERE {LATEST.format(t='scrape_log')}")]
    log = [r for r in log if r["shop"] in names]
    known = {r["shop"] for r in log}
    for s in [ref] + comps:
        if s["name"] not in known:
            log.append({"shop": s["name"], "method": "", "products": 0, "in_stock": 0, "day": "",
                        "error": "pas de boutique en ligne avec prix : suivi par les publicités"
                        if not s.get("url") else "pas encore collecté"})

    data = {
        "updated": _now().strftime("%d/%m/%Y %H:%M"), "ads_day": ad_day or "", "ad_check": ad_check,
        "reference": ref["name"], "shops": shops, "ads": ads, "stopped": stopped,
        "products": products, "log": log,
    }
    (site / "data.js").write_text("window.DATA = " + json.dumps(data, ensure_ascii=False) + ";\n", encoding="utf-8")
    return data

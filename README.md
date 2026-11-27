# Maison L'Orchidée – veille concurrence

Every day, a robot on GitHub collects:

- **Active Meta ads** (Facebook + Instagram, Tunisia) of pastry shops and caterers: your tracked
  competitors, Maison L'Orchidée itself, and every other pastry advertiser it finds by keyword.
- **The boxes (coffrets) and products** sold online by competitors that have a shop with prices
  (price, pieces, weight, price per piece / per kilo, new products, price changes).

Pastry shops don't sell the same products (each has its own boxes), so nothing is matched
product-to-product: the dashboard shows each shop's offer and ads side by side.

Dashboard tabs: overview (tracked shops + other pastry advertisers), active ads (filter by shop,
type, new), boxes & prices, stopped ads, collection status.

## Change the competitors

Edit **competitors.yaml** (on GitHub: open the file, click the pencil, save). The next run uses it.

- `name`: shown in the dashboard · `url`: online shop with prices (`""` if none) ·
  `fb_name`: Facebook page name as shown in the Meta Ad Library
- `ad_keywords`: words searched in the Ad Library every day

## Files

- **run.bat**: collect on this PC and open the dashboard · **open_dashboard.bat**: open it without collecting
- **docs/**: the dashboard (static page, published with GitHub Pages)
- **data/orchidee.db**: history (SQLite). On GitHub it is kept on the "data" release, not in the repo.
- **pastry.py**: what counts as a pastry ad, product types, pieces / weight reading

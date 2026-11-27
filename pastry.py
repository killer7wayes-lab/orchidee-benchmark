"""Pastry / caterer rules (no AI): which ads count, what they sell, and box sizes.

Pastry shops don't sell the same products (each has its own boxes and packs), so the
dashboard shows each shop's offer side by side instead of matching products.
"""
import datetime as dt
import re

from normalize import clean

# words that make an ad about pastry / catering (French, Tunisian Arabic, Arabic)
PASTRY = re.compile(
    r"p[aâ]tisser|patissier|g[aâ]teau|cake|traiteur|baklaw|mlabe?s|kaak|zrir|sabl[ée]|chocolat|confiser|"
    r"pi[eè]ce mont[ée]e|bouch[ée]es?|viennoiser|croissant|douceurs?|macaron|petits? fours?|tarte|"
    r"cocktail sal|plateaux? sal|buffet|dragée|مرطبات|حلويات|حلو|بقلاو|كعك|ملبس|مقروض|غريبة|طرط|جاتو|مملحات|"
    r"زريرة|بسكوي|شوكولا", re.I)
# advertisers that pastry words catch by accident (stories, apps, cosmetics, hotels...)
JUNK = re.compile(
    r"drama|stor(y|ies)|novel|roman|book|livre|biblioth|short|reel|tales|binge|\bapp\b|casino|game|"
    r"cosm|beaut|\bpara\b|parapharm|\bspa\b|hotel|alibaba|enfants?|kids|d[ée]co\b|bricolage|cholesterol|"
    r"formation|academy|acad[ée]mie|school|scoolinary|ceo|music|song|centre|center|تكوين|التكوين|أكاديمية|الاكاديمية|"
    r"brod|design|store|energy|formac|اكاديمية|دورات|chaussure|shoes?\b|pullman|coffee|training|coaching|"
    r"[ée]cole|emballage|packaging|laborator|serveurs|respira|maxshop|journaly|luxeria|laser|تجهيزات", re.I)
# a shop name that says pastry / sweets on its own
NAME = re.compile(PASTRY.pattern + r"|d[ée]lices?|fondant|biscuit|gato|\btarts?\b|choco|gourmand|sucr[ée]", re.I)
# a shop selling to Tunisian customers: price, order, delivery, booking or a phone number
SELLS = re.compile(
    r"\b(dt|tnd)\b|\d\s?د\.?ت|دينار|prix|commande|commander|livraison|disponible|r[ée]serv|whatsapp|"
    r"اطلب|أطلب|التوصيل|توصيل|سوم|السعر|متوفر|حجز|واتساب|\b\d{2}\s?\d{3}\s?\d{3}\b", re.I)


def is_pastry_ad(advertiser: str, text: str) -> bool:
    """Untracked advertiser: keep only pastry shops and caterers."""
    if JUNK.search(advertiser or ""):
        return False
    if NAME.search(advertiser or ""):
        return True
    return len(PASTRY.findall(text or "")) >= 3 and bool(SELLS.search(text or ""))


# what an ad (or a product) is about; an ad can be several
CATEGORIES = [
    ("Coffrets", r"coffret|bo[iî]te|box|ballotin|corbeille|cadeau|هدية|علبة"),
    ("Mariage", r"mariage|wedding|pi[eè]ce mont[ée]e|fian[cç]ailles|عرس|خطوبة|dragée"),
    ("Anniversaire", r"anniversaire|birthday|bougie|عيد ميلاد"),
    ("Salé / traiteur", r"sal[ée]|traiteur|buffet|cocktail|plateau|brick|mini.?pizza|quiche|مملحات"),
    ("Pâtisserie tunisienne", r"baklaw|mlabe?s|kaak|makrou?d|ghraiba|zrir|bjaouia|tunisien|تونسي|بقلاو|كعك|ملبس|مقروض|غريبة|زريرة"),
    ("Gâteaux & entremets", r"g[aâ]teau|entremet|tarte|cheesecake|layer cake|طرط|جاتو"),
    ("Chocolat", r"chocolat|praline|truffe|شوكولا"),
    ("Viennoiserie", r"viennoiser|croissant|brioche|pain au"),
    ("Fêtes & saisons", r"ramadan|a[iï]d|mouled|mawlid|no[eë]l|r[ée]veillon|fin d.ann[ée]e|saint.valentin|f[eê]te des m[eè]res|رمضان|عيد|مولد"),
    ("Promo", r"promo|solde|remise|r[ée]duction|-\s?\d{1,2}\s?%|offert|gratuit|black friday|white friday|تخفيض|عرض"),
]
_CAT = [(n, re.compile(p, re.I)) for n, p in CATEGORIES]


def categories(text: str) -> list:
    t = text or ""
    return [n for n, rx in _CAT if rx.search(t)]


BOX = re.compile(r"coffret|bo[iî]te|box|ballotin|corbeille|plateau|assortiment|panier|pack|barquette", re.I)
_PIECES = re.compile(r"(\d{1,4})\s*(?:pi[eè]ces?|pcs?|pc|pièce)\b", re.I)
_WEIGHT = re.compile(r"(\d+(?:[.,]\d+)?)\s*(kg|g|gr|grs|grammes?)\b", re.I)


def box_size(name: str):
    """(pieces, grams) read from a product name such as 'Coffret floral 50 pièces' or 'Baklawa 500g'."""
    n = clean(name)
    p = _PIECES.search(n)
    w = _WEIGHT.search(n)
    grams = None
    if w:
        v = float(w.group(1).replace(",", "."))
        grams = round(v * 1000) if w.group(2).lower() == "kg" else round(v)
    return (int(p.group(1)) if p else None), grams


_MONTHS = {"jan": 1, "janv": 1, "fev": 2, "fevr": 2, "feb": 2, "mar": 3, "mars": 3, "avr": 4, "apr": 4,
           "mai": 5, "may": 5, "juin": 6, "jun": 6, "juil": 7, "jul": 7, "aou": 8, "aout": 8, "aug": 8,
           "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dec": 12}


def started_date(s: str):
    """'12 nov. 2026' / 'Nov 12, 2026' (Ad Library card) -> date, else None."""
    t = clean(s).replace(".", " ")
    m = re.search(r"(\d{1,2}) ([a-z]+) (\d{4})", t) or re.search(r"([a-z]+) (\d{1,2}) (\d{4})", t)
    if not m:
        return None
    a, b, y = m.groups()
    day, mon = (a, b) if a.isdigit() else (b, a)
    month = _MONTHS.get(mon[:4]) or _MONTHS.get(mon[:3])
    try:
        return dt.date(int(y), month, int(day)) if month else None
    except ValueError:
        return None

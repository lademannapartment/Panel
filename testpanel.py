import calendar
import datetime
import hmac
import html
import json
import re
import unicodedata
from zoneinfo import ZoneInfo

import altair as alt
import gspread
import pandas as pd
import streamlit as st
from google.oauth2.service_account import Credentials

st.set_page_config(page_title="Panel właściciela", page_icon="🏠", layout="centered")

# ===== Настройки =====
SPREADSHEET_ID = "1zQNxhKvx4zf-OQuFIeKS6WR7TDs6-h5oLGEmOcnxn1A"
SHEET_NAME = "Doby"
YEAR = 2027
# Владельцы задаются в секретах Streamlit: [owners.ЛОГИН] с полями password и units.
ALL_LABEL = "Razem"

# Структура листа «Doby» (блок квартиры = 5 колонок: Nr id | Data | Portal | Cena | Uwagi)
NAME_ROW = 6          # строка с названием квартиры
DATA_START_ROW = 8    # первая строка с датами
OFF_DATE = 1
OFF_PORTAL = 2
OFF_PRICE = 3
OFF_INFO = 2          # «Sprzątanie / Check out / Check in» в строках 1–3

OWNER_STAY_WORDS = ("właściciel", "wlasciciel")
MONTHS_PL = ["Styczeń", "Luty", "Marzec", "Kwiecień", "Maj", "Czerwiec",
             "Lipiec", "Sierpień", "Wrzesień", "Październik", "Listopad", "Grudzień"]
WEEKDAYS_PL = ["Pn", "Wt", "Śr", "Cz", "Pt", "So", "Nd"]

PORTAL_COLORS = {
    "booking": "#2f6fed",
    "blokada": "#fc8eac",  # flamingo — jedna blokada, jak w arkuszu
    "przelew": "#1f9d61",
}
OWNER_COLOR = "#8e44ad"
OTHER_PORTAL_COLOR = "#f39c12"
FREE_STYLE = "background:rgba(128,128,128,0.22);color:inherit;opacity:0.7;"

# Старая статистика (2025–2026) — arkusz «Panel Poglądowy»
# Dla każdego arkusza: które apartamenty (wzorzec w tytule) i gdzie leży kolumna
# «Suma miesiąc» dla danego roku: {rok: (indeks wiersza nagłówka, {apartament: kolumna})}.
OLD_SPREADSHEET_ID = "13BZQL1WZ7yt6GlofhoLYr5D_X35_PQUtIW4kh5URhaE"
OLD_SHEETS = {
    "Grunwaldzka 515/1": {
        "units": {r"\bleaf\b": 0, r"\bnest\b": 1, r"\bsquare\b": 2, r"\btwig\b": 3},
        "years": {2025: (6, {0: 43, 1: 44, 2: 45, 3: 46}),
                  2026: (22, {0: 43, 1: 44, 2: 45, 3: 46})},
    },
    "Legionów": {
        "units": {r"\bbay\b": 0, r"\bmirror\b": 1, r"\bbeacon\b": 2},
        "years": {2025: (6, {0: 32, 1: 33, 2: 34}),
                  2026: (22, {0: 32, 1: 33, 2: 34})},
    },
    "Jagiellońska 10k/98": {
        "units": {r"\bwave\b": 0},
        "years": {2025: (6, {0: 13}),
                  2026: (22, {0: 13})},
    },
    "Pow 3b/66": {
        "units": {r"\bboho\b": 0},
        "years": {2025: (6, {0: 13}),
                  2026: (22, {0: 13})},
    },
    "Podwale 24/4 - HONEY": {
        "units": {r"\bhoney\b": 0},
        "years": {2025: (6, {0: 13}),
                  2026: (22, {0: 13})},
    },
    "Grota": {
        "units": {r"\bmercury\b": 0, r"\bhostel\b": 1, r"\bearth\b": 2, r"\bmars\b": 3,
                  r"\bjupiter\b": 4, r"\bsaturn\b": 5, r"\buranus\b": 6, r"\bneptune\b": 7,
                  r"\bpluto\b": 8, r"milky ?way": 9, r"\bsunlight\b": 10},
        "years": {2025: (6, {i: 129 + i for i in range(11)}),
                  2026: (22, {i: 129 + i for i in range(11)})},
    },
    "Chlebnicka 37/38 m4": {
        "units": {r"\bluna\b": 0, r"\blibertas\b": 1},
        "years": {2025: (6, {0: 23, 1: 24}),
                  2026: (22, {0: 23, 1: 24})},
    },
    "Wejhera 13/14": {
        "units": {r"\bshark\b": 0, r"\bpiggy\b": 1, r"\bturtle\b": 2},
        "years": {2025: (6, {0: 33, 1: 34, 2: 35}),
                  2026: (22, {0: 33, 1: 34, 2: 35})},
    },
    "Seredyńskiego 13/6": {
        "units": {r"seredino blue": 0, r"seredino green": 1, r"seredino relax": 2, r"seredino navy": 3},
        "years": {2025: (6, {0: 47, 1: 48, 2: 49, 3: 50}),
                  2026: (22, {0: 47, 1: 48, 2: 49, 3: 50})},
    },
    "Kozietulskiego 15/6 ": {
        "units": {r"\bumbrella\b": 0, r"\bduo\b": 1, r"\bteddy\b": 2, r"\bcircus\b": 3,
                  r"\bbonjour\b": 4},
        "years": {2025: (6, {i: 53 + i for i in range(5)}),
                  2026: (22, {i: 53 + i for i in range(5)})},
    },
    "Starowiejska 62a/233": {
        "units": {r"\blaura\b": 0},
        "years": {2025: (6, {0: 13}),
                  2026: (22, {0: 13})},
    },
    "Zelwerowicza 27": {
        "units": {r"\bocean\b": 0, r"\bsandcastle\b": 1, r"\bcoral\b": 2},
        "years": {2025: (6, {0: 33, 1: 34, 2: 35}),
                  2026: (22, {0: 33, 1: 34, 2: 35})},
    },
    "Swiętego ducha 41/43 M11": {
        "units": {r"\bjungle\b": 0, r"\brose\b": 1, r"\bparis\b": 2},
        "years": {2025: (6, {0: 33, 1: 34, 2: 35}),
                  2026: (22, {0: 33, 1: 34, 2: 35})},
    },
    "Chylońska 106/4": {
        "units": {r"\bsailor\b": 0},
        "years": {2025: (6, {0: 13}),
                  2026: (22, {0: 13})},
    },
    "Długi targ 25/27 m.8": {
        "units": {r"\bheaven\b": 0},
        "years": {2025: (6, {0: 13}),
                  2026: (22, {0: 13})},
    },
    "Rzeczypospolitej 7d/47": {
        "units": {r"\bpanorama\b": 0},
        "years": {2025: (6, {0: 13}),
                  2026: (22, {0: 13})},
    },
    "Chrobrego 5a/4, Morska 47b/15": {
        "units": {r"\bbig ben\b": 0, r"\bcracov\b": 1, r"\bbreslau\b": 2, r"\bmanhattan\b": 3,
                  r"\broma\b": 4, r"\bmotlava\b": 5, r"\bbirch\b": 6, r"\bbohos\b": 7},
        "years": {2025: (6, {i: 83 + i for i in range(8)}),
                  2026: (22, {i: 83 + i for i in range(8)})},
    },
    "Trakt 99": {
        "units": {r"\balpha\b": 0, r"\bbeta\b": 1, r"\bgamma\b": 2, r"\brout\b": 3, r"\bqueem\b": 4},
        "years": {2025: (6, {i: 54 + i for i in range(5)}),
                  2026: (22, {i: 54 + i for i in range(5)})},
    },
    "Głęboka 14/5": {
        "units": {r"\bcreative\b": 0, r"\bworld\b": 1, r"\blama\b": 2, r"\bcolourful\b": 3,
                  r"\bdolce\b": 4},
        "years": {2025: (6, {i: 54 + i for i in range(5)}),
                  2026: (22, {i: 54 + i for i in range(5)})},
    },
    "SOPOT Żeromskiego 43/26": {
        "units": {r"\bdeer\b": 0, r"\belk\b": 1, r"\bbalance\b": 2, r"\bfunky\b": 3,
                  r"\barray\b": 4, r"\bsurf\b": 5},
        "years": {2025: (6, {i: 64 + i for i in range(6)}),
                  2026: (22, {i: 64 + i for i in range(6)})},
    },
    "Okoniewskiego 5/1": {
        "units": {r"blue room": 0, r"green room": 1, r"orange room": 2},
        "years": {2025: (6, {0: 33, 1: 34, 2: 35}),
                  2026: (22, {0: 33, 1: 34, 2: 35})},
    },
    "Zimna 7a/5": {
        "units": {r"\bseashell\b": 0},
        "years": {2025: (6, {0: 11}),
                  2026: (22, {0: 11})},
    },
    "Pomorska 82b/62": {
        "units": {r"\bcoconut\b": 0},
        "years": {2025: (6, {0: 11}),
                  2026: (22, {0: 11})},
    },
    "Sukiennicza 19B/4": {
        "units": {r"\bruby\b": 0, r"\bsilver\b": 1, r"\bbronze\b": 2},
        "years": {2026: (7, {0: 17, 1: 18, 2: 19})},
    },
    "Chmielna 109C": {
        "units": {r"\bgranaria\b": 0},
        "years": {2026: (7, {0: 7})},
    },
    "Pańska 9/4": {
        "units": {r"casa verde": 0, r"casa pluma": 1},
        "years": {2026: (137, {0: 12, 1: 13})},
    },
    "Wieniawskiego 15/6": {
        "units": {r"\bbengal\b": 0, r"\bbirman\b": 1, r"\bsiamese\b": 2, r"\bmaine\b": 3,
                  r"scot+ish fold": 4, r"\bragdoll\b": 5},
        "years": {2026: (7, {i: 31 + i for i in range(6)})},
    },
    "Katarzynki 4/2 ": {
        "units": {r"\bindustrial\b": 0, r"\bloft\b": 1, r"\bnordic\b": 2, r"\bwoody\b": 3},
        "years": {2026: (7, {i: 22 + i for i in range(4)})},
    },
    "Pow 3a/15": {
        "units": {r"swish": 0},
        "years": {2025: (6, {0: 11}),
                  2026: (22, {0: 11})},
    },
    "Szemud Więźniów Sztuthofu 18": {
        "units": {r"nawypasie(?!.*grand)": 0, r"grand": 1},
        "years": {2025: (6, {0: 18}),
                  2026: (23, {0: 18, 1: 19})},
    },
}
OLD_YEARS = (2025, 2026)

# Dodatkowe źródło historii dla wybranych apartamentów (np. Sucha) — inny arkusz,
# dane do podanej daty (od niej odpowiada główny arkusz / kalendarz).
# Klucz = nazwa apartamentu z [owners.*].units w secrets.
EXTRA_HISTORY = {
    "Bloom Apartment with Sauna & Gym, 5 Min to Baltic Sea & Polsat Plus Arena": {
        "spreadsheet_id": "17mwbPQX-CGEMTNmDXBs00ICznqtx9Jp-aDP36kGFSSY",
        "sheet": "Doby 2026",
        "title": "Sucha 37a/103 Bloom Apartment",
        "until": datetime.date(2026, 10, 1),
    },
}

# Календарь: октябрь–декабрь 2026, затем весь 2027 (дни 2026 берутся из листа «Doby»).
CAL_START = datetime.date(2026, 10, 1)
CAL_MONTHS = [(2026, 10), (2026, 11), (2026, 12)] + [(YEAR, m) for m in range(1, 13)]


# ===== Загрузка данных =====
@st.cache_data(ttl=300)
def load_grid():
    """Zwraca (dane arkusza, moment pobrania). Moment pokazujemy na ekranie."""
    creds_dict = json.loads(st.secrets["GOOGLE_CREDENTIALS_JSON"])
    creds = Credentials.from_service_account_info(
        creds_dict, scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"])
    client = gspread.authorize(creds)
    worksheet = client.open_by_key(SPREADSHEET_ID).worksheet(SHEET_NAME)
    # Serwer działa w UTC, pokazujemy czas polski.
    return worksheet.get_all_values(), datetime.datetime.now(ZoneInfo("Europe/Warsaw")).replace(tzinfo=None)


@st.cache_data(ttl=3600)
def load_extra_sheet(spreadsheet_id, sheet_name):
    creds_dict = json.loads(st.secrets["GOOGLE_CREDENTIALS_JSON"])
    creds = Credentials.from_service_account_info(
        creds_dict, scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"])
    client = gspread.authorize(creds)
    return client.open_by_key(spreadsheet_id).worksheet(sheet_name).get_all_values()


@st.cache_data(ttl=3600)
def load_old_sheet(sheet_name):
    creds_dict = json.loads(st.secrets["GOOGLE_CREDENTIALS_JSON"])
    creds = Credentials.from_service_account_info(
        creds_dict, scopes=["https://www.googleapis.com/auth/spreadsheets.readonly"])
    client = gspread.authorize(creds)
    grid = client.open_by_key(OLD_SPREADSHEET_ID).worksheet(sheet_name).get_all_values()
    return parse_old_sheet(grid, OLD_SHEETS[sheet_name])


def old_num(text):
    cleaned = re.sub(r"[\s\xa0]", "", text or "").replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def parse_old_sheet(grid, config):
    """{indeks apartamentu: {rok: [12 kwot]}} z kolumn «Suma miesiąc»."""
    def cell(r, c):
        return grid[r][c] if r < len(grid) and c < len(grid[r]) else ""

    result = {}
    for year, (header_row, columns) in config["years"].items():
        for unit_idx, col in columns.items():
            monthly = [old_num(cell(header_row + 1 + m, col)) for m in range(12)]
            result.setdefault(unit_idx, {})[year] = monthly
    return result


def old_history(units):
    """{rok: {tytuł apartamentu: [12 kwot]}} tylko dla apartamentów z arkuszy historycznych."""
    history = {year: {} for year in OLD_YEARS}
    for sheet_name, config in OLD_SHEETS.items():
        parsed = None
        for u in units:
            title = u["info"]["title"]
            idx = next((i for pattern, i in config["units"].items()
                        if re.search(pattern, title, re.IGNORECASE)), None)
            if idx is None:
                continue
            if parsed is None:
                parsed = load_old_sheet(sheet_name)
            for year, monthly in parsed.get(idx, {}).items():
                history[year][title] = monthly
    # Październik–grudzień 2026: suma z wiersza SUMA w głównym arkuszu Doby.
    for u in units:
        title = u["info"]["title"]
        if title not in history[2026]:
            continue
        monthly = list(history[2026][title])
        for m in (10, 11, 12):
            if u["info"].get("limited"):
                monthly[m - 1] = sum(d["price"] for d in u["cal_days"]
                                     if d["kind"] == "booked" and d["date"].year == 2026
                                     and d["date"].month == m)
                continue
            row = u["info"].get("monthly_ym", {}).get((2026, m))
            if row:
                monthly[m - 1] = row["suma"]
        history[2026][title] = monthly
    return history


def norm(text):
    return re.sub(r"\s+", " ", str(text)).strip()


def cell(grid, r, c):
    if 0 <= r < len(grid) and 0 <= c < len(grid[r]):
        return str(grid[r][c]).strip()
    return ""


def find_block_start(grid, sheet_name, prefix=False):
    """Колонка начала блока квартиры (0-based) или None."""
    target = norm(sheet_name)
    for i, value in enumerate(grid[NAME_ROW - 1]):
        name = norm(value)
        # prefix=True: w arkuszu historii nazwa ma dopisek z notatką po nazwie apartamentu
        if name == target or (prefix and name.startswith(target)):
            return i - OFF_DATE
    return None


def parse_day(text):
    m = re.match(r"^(\d{2})\.(\d{2})\.(\d{4})", text)
    if not m:
        return None
    try:
        return datetime.date(int(m[3]), int(m[2]), int(m[1]))
    except ValueError:
        return None


def parse_money(text):
    s = re.sub(r"[^0-9,.\-]", "", text).replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


def parse_pct(text):
    m = re.search(r"-?\d+(?:[.,]\d+)?", text)
    return float(m.group().replace(",", ".")) if m else 0.0


def parse_int(text):
    try:
        return int(float(text.strip().replace(",", ".")))
    except ValueError:
        return 0


def load_unit(grid, c, title):
    info = {
        "title": title,
        "cleaning": cell(grid, 0, c + OFF_INFO),
        "check_out": cell(grid, 1, c + OFF_INFO),
        "check_in": cell(grid, 2, c + OFF_INFO),
        # Link do Booking z wiersza „Link:” w arkuszu (wiersz 5).
        "link": cell(grid, 4, c + OFF_INFO).strip(),
    }
    # Итоги месяца из самой таблицы: строка «SUMA» (доход), «Ob» (занятость),
    # следующая строка «ŚREDNIA» (средняя цена за ночь) и количество броней.
    monthly = {}      # tylko YEAR: {miesiąc: ...}
    monthly_ym = {}   # wszystkie lata: {(rok, miesiąc): ...}
    last_day = None
    for r in range(DATA_START_ROW - 1, len(grid)):
        day = parse_day(cell(grid, r, c + OFF_DATE))
        if day is not None:
            last_day = day
        if cell(grid, r, c + OFF_PORTAL) == "SUMA" and last_day is not None:
            row = {
                "ob": parse_pct(cell(grid, r, c + OFF_DATE)),
                "suma": parse_money(cell(grid, r, c + OFF_PRICE)),
                "avg": parse_money(cell(grid, r + 1, c + OFF_PRICE)),
                "bookings": parse_int(cell(grid, r + 1, c + OFF_DATE)),
            }
            monthly_ym[(last_day.year, last_day.month)] = row
            if last_day.year == YEAR:
                monthly[last_day.month] = row
    info["monthly"] = monthly
    info["monthly_ym"] = monthly_ym
    days = []
    for r in range(DATA_START_ROW - 1, len(grid)):
        day = parse_day(cell(grid, r, c + OFF_DATE))
        if day is None or day.year != YEAR:
            continue
        portal = cell(grid, r, c + OFF_PORTAL)
        price = parse_money(cell(grid, r, c + OFF_PRICE))
        days.append({"date": day, "portal": portal, "price": price,
                     "kind": day_kind(portal, price)})
    days.sort(key=lambda d: d["date"])
    return info, days


def day_kind(portal, price):
    if any(word in portal.lower() for word in OWNER_STAY_WORDS):
        return "owner"
    if portal or price > 0:
        return "booked"
    return "free"


def load_history(grid, c, start, end=None):
    """Dni z arkusza Doby od daty start do end (domyślnie do końca roku przed YEAR)."""
    end = end or datetime.date(YEAR, 1, 1)
    days = []
    for r in range(DATA_START_ROW - 1, len(grid)):
        day = parse_day(cell(grid, r, c + OFF_DATE))
        if day is None or not (start <= day < end):
            continue
        portal = cell(grid, r, c + OFF_PORTAL)
        price = parse_money(cell(grid, r, c + OFF_PRICE))
        days.append({"date": day, "portal": portal, "price": price,
                     "kind": day_kind(portal, price)})
    days.sort(key=lambda d: d["date"])
    return days


def build_stays(days):
    stays, cur = [], None
    for d in days:
        if d["kind"] != "booked":
            if cur:
                stays.append(cur)
                cur = None
            continue
        if cur and d["date"] - cur["last"] == datetime.timedelta(days=1):
            cur["last"] = d["date"]
            cur["nights"] += 1
            cur["revenue"] += d["price"]
            cur["portal"] = cur["portal"] or d["portal"]
        else:
            if cur:
                stays.append(cur)
            cur = {"first": d["date"], "last": d["date"], "nights": 1,
                   "revenue": d["price"], "portal": d["portal"]}
    if cur:
        stays.append(cur)
    return stays


def fmt_money(value):
    return f"{value:,.2f} zł".replace(",", " ").replace(".", ",")


def average(values):
    return sum(values) / len(values) if values else 0.0


def portal_group(portal):
    text = portal.lower()
    for name, key in (("Booking", "booking"), ("Blokada", "blokada"), ("Przelew", "przelew")):
        if key in text:
            return name
    return "Inny"


def portal_color(portal, kind):
    if kind == "owner":
        return OWNER_COLOR
    text = portal.lower()
    for key, color in PORTAL_COLORS.items():
        if key in text:
            return color
    return OTHER_PORTAL_COLOR


def unit_metrics(days):
    booked = [d for d in days if d["kind"] == "booked"]
    owner = sum(1 for d in days if d["kind"] == "owner")
    free = sum(1 for d in days if d["kind"] == "free")
    revenue = sum(d["price"] for d in booked)
    nights = len(booked)
    year_days = (datetime.date(YEAR, 12, 31) - datetime.date(YEAR, 1, 1)).days + 1
    available = year_days - owner
    return {
        "nights": nights,
        "revenue": revenue,
        "owner": owner,
        "free": free,
        "available": available,
        "occupancy": round(100 * nights / available) if available else 0,
        "avg": revenue / nights if nights else 0.0,
        "booked_days": booked,
    }




def is_limited(units):
    """Właściciel z min_date/max_date: liczby tylko z dni w zakresie, bez sum z arkusza."""
    return any(u["info"].get("limited") for u in units)


def monthly_summary(selected, days):
    """Итоги по месяцам: для одной квартиры берём строки таблицы,
    для «Razem» суммируем квартиры и пересчитываем занятость и среднюю цену."""
    result = {}
    if is_limited(selected):
        stats = monthly_stats(days)
        for m in range(1, 13):
            bookings = sum(1 for u in selected for s in u["stays"]
                           if s["first"].month == m and "blokada" not in s["portal"].lower())
            nights = stats[m]["nights"]
            available = calendar.monthrange(YEAR, m)[1] * len(selected) - stats[m]["owner"]
            result[m] = {
                "suma": stats[m]["revenue"],
                "avg": stats[m]["revenue"] / nights if nights else 0.0,
                "ob": round(100 * nights / available, 2) if available else 0.0,
                "bookings": bookings,
            }
        return result
    if len(selected) == 1:
        sheet = selected[0]["info"]["monthly"]
        for m in range(1, 13):
            row = sheet.get(m, {"suma": 0.0, "avg": 0.0, "ob": 0.0, "bookings": 0})
            result[m] = dict(row)
        return result

    stats = monthly_stats(days)
    for m in range(1, 13):
        suma = sum(u["info"]["monthly"].get(m, {}).get("suma", 0.0) for u in selected)
        bookings = sum(u["info"]["monthly"].get(m, {}).get("bookings", 0) for u in selected)
        nights = stats[m]["nights"]
        available = calendar.monthrange(YEAR, m)[1] * len(selected) - stats[m]["owner"]
        result[m] = {
            "suma": suma,
            "avg": suma / nights if nights else 0.0,
            "ob": round(100 * nights / available, 2) if available else 0.0,
            "bookings": bookings,
        }
    return result


def shift_ym(ym, delta):
    """Przesuwa (rok, miesiąc) o delta miesięcy."""
    index = ym[0] * 12 + (ym[1] - 1) + delta
    return index // 12, index % 12 + 1


def in_cal_range(ym):
    """Czy miesiąc mieści się w zakresie, dla którego są dane (od CAL_START do końca YEAR)."""
    return CAL_START <= datetime.date(ym[0], ym[1], 1) < datetime.date(YEAR + 1, 1, 1)


def shift_cal_month(delta, months=None):
    """Przesuwa wybrany miesiąc kalendarza o delta (-1 wstecz, +1 do przodu)."""
    months = months or CAL_MONTHS
    index = months.index(st.session_state["cal_ym"]) + delta
    st.session_state["cal_ym"] = months[max(0, min(index, len(months) - 1))]


def calendar_metrics(units, year, month):
    """Итоги месяца по дням (для месяцев, где нет строки SUMA в листе: 2026)."""
    owner = nights = 0
    revenue = 0.0
    bookings = 0
    for u in units:
        # Liczba rezerwacji: wiersz «LS» pod SUMA w arkuszu; bez niego liczymy pobyty z dni.
        sheet_row = None if u["info"].get("limited") else u["info"].get("monthly_ym", {}).get((year, month))
        month_days = [d for d in u["cal_days"] + u["days"]
                      if d["date"].year == year and d["date"].month == month]
        owner += sum(1 for d in month_days if d["kind"] == "owner")
        booked = [d for d in month_days if d["kind"] == "booked"]
        nights += len(booked)
        revenue += sum(d["price"] for d in booked)
        all_days = sorted(u["cal_days"] + u["days"], key=lambda d: d["date"])
        # Blokada (zamknięta data) to nie rezerwacja gościa, więc nie liczy się w «Rezerwacje».
        if sheet_row:
            bookings += sheet_row["bookings"]
        else:
            bookings += sum(1 for s in build_stays(all_days)
                            if s["first"].year == year and s["first"].month == month
                            and "blokada" not in s["portal"].lower())
    available = calendar.monthrange(year, month)[1] * len(units) - owner
    return {
        "suma": revenue,
        "avg": revenue / nights if nights else 0.0,
        "ob": round(100 * nights / available, 2) if available else 0.0,
        "bookings": bookings,
    }


def monthly_stats(days):
    stats = {m: {"nights": 0, "revenue": 0.0, "owner": 0} for m in range(1, 13)}
    for d in days:
        m = d["date"].month
        if d["kind"] == "booked":
            stats[m]["nights"] += 1
            stats[m]["revenue"] += d["price"]
        elif d["kind"] == "owner":
            stats[m]["owner"] += 1
    return stats


# ===== Календарь =====
def aggregate_by_date(days):
    agg = {}
    for d in days:
        a = agg.setdefault(d["date"], {"booked": 0, "owner": 0, "total": 0,
                                       "portal": "", "price": 0.0})
        a["total"] += 1
        if d["kind"] == "booked":
            a["booked"] += 1
            a["price"] += d["price"]
            a["portal"] = a["portal"] or d["portal"]
        elif d["kind"] == "owner":
            a["owner"] += 1
    return agg


def render_html_table(df, highlight_last=False, best_cells=frozenset(), strong_cells=frozenset()):
    """Таблица в HTML: на телефоне меньше шрифт и отступы, длинные таблицы прокручиваются."""
    head = "".join(f"<th>{html.escape(str(c))}</th>" for c in df.columns)
    last = len(df) - 1
    body = ""
    for i, row in enumerate(df.itertuples(index=False)):
        cls = ' class="total"' if highlight_last and i == last else ""
        cells = "".join(
            f'<td class="strong">{html.escape(str(v))}</td>' if (i, j) in strong_cells
            else f'<td class="best">{html.escape(str(v))}</td>' if (i, j) in best_cells
            else f"<td>{html.escape(str(v))}</td>"
            for j, v in enumerate(row))
        body += f"<tr{cls}>" + cells + "</tr>"
    st.markdown(
        """
<style>
.ptable-wrap {overflow-x:auto; border:1px solid rgba(128,128,128,0.35); border-radius:10px; background:transparent; color:inherit;}
.ptable {width:100%; border-collapse:collapse; font-size:14px; color:inherit;}
.ptable th, .ptable td {padding:7px 10px; border-bottom:1px solid rgba(128,128,128,0.25); text-align:left; color:inherit; white-space:nowrap;}
.ptable th {background:rgba(128,128,128,0.18); font-weight:600; font-size:12px; opacity:0.85;}
.ptable tr:last-child td {border-bottom:none;}
.ptable tr.total td {background:rgba(40,167,69,0.25); font-weight:700;}
.ptable td.best {background:#ffe08a; color:#1f2937; font-weight:700;}
.ptable td.strong, .ptable tr.total td.strong {background:#facc15; color:#111827; font-weight:800; font-size:15px; box-shadow:inset 0 0 0 2px #eab308;}
@media (max-width: 640px) {
  .ptable {font-size:12px;}
  .ptable th, .ptable td {padding:5px 5px;}
  .ptable th {font-size:10px;}
}
</style>
""" + f'<div class="ptable-wrap"><table class="ptable"><thead><tr>{head}</tr></thead>'
        f'<tbody>{body}</tbody></table></div>',
        unsafe_allow_html=True,
    )


def render_calendar(days, year, month):
    agg = aggregate_by_date(days)
    first_weekday, n_days = calendar.monthrange(year, month)
    today = today_pl()

    cells = [f'<div class="cal-head">{w}</div>' for w in WEEKDAYS_PL]
    cells += ['<div></div>'] * first_weekday
    booked_nights, slots = 0, 0

    for day in range(1, n_days + 1):
        date = datetime.date(year, month, day)
        a = agg.get(date)
        label, tip, price_lbl = "", "", ""
        if a:
            slots += a["total"]
        if a and a["booked"]:
            booked_nights += a["booked"]
            color = portal_color(a["portal"], "booked")
            style = f"background:{color};color:#fff;"
            label = html.escape(a["portal"] or "Rezerwacja")
            if a["total"] > 1:
                label = f"{a['booked']}/{a['total']} · {label}"
            price_lbl = fmt_money(a["price"])
            tip = f"{a['portal'] or 'Rezerwacja'} · {price_lbl}"
        elif a and a["owner"]:
            style = f"background:{OWNER_COLOR};color:#fff;"
            label = "Właściciel"
            tip = "Pobyt właściciela"
        elif a:
            style = FREE_STYLE
        else:
            style = "background:rgba(128,128,128,0.12);color:inherit;opacity:0.5;"
        today_cls = " today" if date == today else ""
        cells.append(
            f'<div class="cal-cell{today_cls}" style="{style}" title="{html.escape(tip)}">'
            f'<div class="cal-day">{day}</div>'
            f'<div class="cal-lbl">{label}</div>'
            f'<div class="cal-price">{price_lbl}</div></div>'
        )

    st.markdown(
        """
<style>
.cal-grid {display:grid; grid-template-columns:repeat(7,1fr); gap:6px;}
.cal-head {text-align:center; font-size:12px; color:#6b7585; font-weight:600; padding-bottom:2px;}
.cal-cell {border-radius:10px; padding:6px 4px; min-height:72px; font-size:13px;}
@media (max-width: 640px) {
  .cal-cell {min-height:52px; padding:4px 2px; border-radius:8px;}
  .cal-day {font-size:12px;}
}
.cal-price {font-size:11px; font-weight:700; margin-top:2px; white-space:nowrap;}
.cal-day {font-weight:700;}
.cal-lbl {font-size:10px; margin-top:2px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;}
.cal-cell.today {outline:2px solid #2f6fed; outline-offset:1px;}
.cal-legend {display:flex; flex-wrap:wrap; gap:4px 10px; font-size:11px; color:inherit; opacity:0.75; margin-top:8px;}
.cal-dot {display:inline-block; width:10px; height:10px; border-radius:3px; margin-right:4px; vertical-align:-1px;}
</style>
""",
        unsafe_allow_html=True,
    )
    st.markdown(f'<div class="cal-grid">{"".join(cells)}</div>', unsafe_allow_html=True)

    legend = [
        ("#2f6fed", "Booking"),
        ("#fc8eac", "Blokada"),
        ("#1f9d61", "Przelew"),
        (OWNER_COLOR, "Właściciel"),
        (OTHER_PORTAL_COLOR, "Inne"),
        ("rgba(128,128,128,0.25)", "Wolne"),
    ]
    items = "".join(
        f'<span><i class="cal-dot" style="background:{c}"></i>{t}</span>' for c, t in legend
    )
    st.markdown(f'<div class="cal-legend">{items}</div>', unsafe_allow_html=True)
    st.caption("Wolne — dzień bez wpisu w tabeli, czyli wolny do rezerwacji.")
    st.caption(f"{MONTHS_PL[month - 1]} {year}: zajęte noce {booked_nights} z {slots}.")


# ===== Статистика =====
def render_extended_stats(selected, show_per_unit):
    days = [d for u in selected for d in u["days"]]
    stays = [s for u in selected for s in u["stays"]]
    total = unit_metrics(days)
    booked = total["booked_days"]

    weekend = [d["price"] for d in booked if d["date"].weekday() in (4, 5)]
    weekday = [d["price"] for d in booked if d["date"].weekday() not in (4, 5)]
    lengths = [s["nights"] for s in stays]
    k1, k3 = st.columns(2)
    free_label = "Wolne noce (wszystkie obiekty)" if show_per_unit else "Wolne noce"
    k1.metric(free_label, total["free"])
    k3.metric("Pobyty właściciela", f"{total['owner']} nocy")
    k4, k5, k6 = st.columns(3)
    k4.metric("Średnia długość pobytu", f"{average(lengths):.1f} nocy" if lengths else "—")
    k5.metric("Najdłuższy pobyt", f"{max(lengths)} nocy" if lengths else "—")
    k6.metric("Liczba pobytów", len(stays))
    st.metric("Śr. cena pt–sb", fmt_money(average(weekend)) if weekend else "—")
    st.metric("Śr. cena nd–czw", fmt_money(average(weekday)) if weekday else "—")

    if show_per_unit:
        st.markdown("##### Porównanie apartamentów")
        rows = []
        for u in selected:
            m = unit_metrics(u["days"])
            rows.append({
                "Apartament": u["info"]["title"],
                "Noce": m["nights"],
                "Obłożenie": f"{m['occupancy']}%",
                "Przychód": fmt_money(m["revenue"]),
                "Śr. za noc": fmt_money(m["avg"]),
                "Pobyty": len(u["stays"]),
            })
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

    st.markdown("##### Podział według portali")
    groups = {}
    for d in booked:
        g = groups.setdefault(portal_group(d["portal"]), {"nights": 0, "revenue": 0.0})
        g["nights"] += 1
        g["revenue"] += d["price"]
    if groups:
        st.dataframe(pd.DataFrame([
            {
                "Portal": name,
                "Noce": g["nights"],
                "Udział nocy": f"{100 * g['nights'] / total['nights']:.0f}%",
                "Przychód": fmt_money(g["revenue"]),
                "Śr. za noc": fmt_money(g["revenue"] / g["nights"]),
            }
            for name, g in sorted(groups.items(), key=lambda x: -x[1]["revenue"])
        ]), hide_index=True, use_container_width=True)
    else:
        st.info("Brak rezerwacji w 2027 roku.")

    st.markdown("##### Najdłuższe pobyty")
    if stays:
        top = sorted(stays, key=lambda s: (-s["nights"], s["first"]))[:5]
        st.dataframe(pd.DataFrame([
            {
                "Zameldowanie": s["first"].strftime("%d.%m.%Y"),
                "Noce": s["nights"],
                "Portal": s["portal"] or "—",
                "Przychód": fmt_money(s["revenue"]),
            }
            for s in top
        ]), hide_index=True, use_container_width=True)
    else:
        st.info("Brak pobytów.")

    owner_dates = sorted(d["date"] for d in days if d["kind"] == "owner")
    if owner_dates:
        st.markdown("##### Pobyt właściciela")
        st.write(", ".join(d.strftime("%d.%m.%Y") for d in owner_dates))


# ===== Вход =====
def today_pl():
    """Dzisiejsza data w Warszawie (serwer działa w UTC)."""
    return datetime.datetime.now(ZoneInfo("Europe/Warsaw")).date()


def login_key(text):
    """Login bez wielkości liter, spacji, znaków i polskich ogonków: «Pańska 9/4» = «panska94»."""
    text = str(text).casefold().replace("ł", "l")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", text)


def parse_address(data):
    start = data.get("history_from")  # необязательно: дата начала истории из Doby
    return {
        "units": list(data["units"]),
        "history_from": datetime.date.fromisoformat(str(start)) if start else None,
    }


def parse_limit(text):
    """Data graniczna z secrets (min_date / max_date, format RRRR-MM-DD) albo None."""
    return datetime.date.fromisoformat(str(text)) if text else None


def load_owners():
    """Jeden login = jeden lub wiele adresów.
    Jeden adres: units / history_from bezpośrednio przy loginie.
    Wiele adresów: [owners.LOGIN.addresses."Adres"] z własnymi units / history_from."""
    raw = st.secrets.get("owners", {})
    owners = {}
    for login, data in raw.items():
        if "addresses" in data:
            addresses = {str(name): parse_address(addr)
                         for name, addr in data["addresses"].items()}
        else:
            addresses = {str(login): parse_address(data)}
        owners[login_key(login)] = {
            "min_date": parse_limit(data.get("min_date")),
            "max_date": parse_limit(data.get("max_date")),
            "password": str(data["password"]),
            "addresses": addresses,
            "group": data.get("group"),  # opcjonalnie: logowania tego samego właściciela
        }
    return owners


def short_title(sheet_name):
    return re.split(r" with | -|,", sheet_name)[0].strip()


def check_login():
    if st.session_state.get("authed"):
        return True
    st.markdown(
        """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;800&display=swap');
html, body, [class*="css"] {font-family:'Inter', sans-serif;}
.stApp {
  background: radial-gradient(700px 420px at 50% 35%, rgba(37,99,235,.10), transparent 70%);
}
.block-container {
  max-width:520px !important; box-sizing:border-box;
  min-height:calc(100vh - 3.75rem); padding:5rem 1rem !important;
  display:flex; flex-direction:column; justify-content:center;
}
.block-container > div {width:100%;}
[data-testid="stForm"] {
  background:rgba(128,128,128,.06); border:1px solid rgba(128,128,128,.25) !important; border-radius:16px;
  box-shadow:0 20px 60px rgba(0,0,0,.12); padding:36px 32px;
}
.login-head {text-align:center; width:100%;}
.login-head svg {display:block; margin:0 auto;}
.login-head .login-h {display:block; width:100%; text-align:center; font-size:1.9rem; font-weight:800; color:inherit; margin:10px 0 6px; padding:0; letter-spacing:-0.01em;}
.login-head p {display:block; width:100%; text-align:center; margin-left:auto; margin-right:auto;}
.login-head a {display:none !important;}
.login-head h1 {font-size:1.9rem; font-weight:800; color:inherit; margin:10px 0 6px; letter-spacing:-0.01em;}
.login-head p {color:inherit; opacity:0.7; font-size:0.95rem; margin:0 0 22px;}
[data-testid="stForm"] label, [data-testid="stForm"] label p {font-weight:500;}
[data-testid="stForm"] input {
  background:rgba(128,128,128,.10) !important; border:1px solid rgba(128,128,128,.3) !important;
  border-radius:10px !important;
}
[data-testid="stForm"] input:focus {border-color:#2563eb !important; box-shadow:0 0 0 1px #2563eb !important;}
[data-testid="stFormSubmitButton"] button {
  background:#2563eb !important; border:none !important; color:#fff !important;
  font-weight:600 !important; border-radius:10px !important; transition:background .15s, box-shadow .15s;
}
[data-testid="stFormSubmitButton"] button:hover {background:#1d4ed8 !important; box-shadow:0 8px 24px rgba(37,99,235,.35);}
[data-testid="stForm"] button {
  background:transparent !important; border:none !important; box-shadow:none !important;
  color:inherit !important; opacity:0.55; padding:0 10px;
}
[data-testid="stForm"] button:hover {opacity:1; background:transparent !important;}
[data-testid="stForm"] [data-testid="stFormSubmitButton"] button {
  background:#2563eb !important; color:#fff !important; opacity:1; padding:0.5rem 1rem;
}
[data-testid="stForm"] [data-testid="stFormSubmitButton"] button:hover {background:#1d4ed8 !important;}
.of-brand-wrap {position:fixed; bottom:12px; left:0; right:0; text-align:center; margin:0 !important; pointer-events:none;}
.of-brand {
  font-size:1.15rem; font-weight:800; letter-spacing:0.02em; display:inline-block;
  background:linear-gradient(90deg,#7dd3fc,#38bdf8,#bae6fd,#0ea5e9,#7dd3fc);
  background-size:300% auto; -webkit-background-clip:text; background-clip:text;
  color:transparent; animation:of-shimmer 4s linear infinite;
}
.of-copy {color:inherit; opacity:0.6; font-size:12px; margin-top:4px;}
@keyframes of-shimmer { to { background-position:300% center; } }
@media (max-width: 640px) {
  .block-container {padding:5rem 0.75rem !important;}
  [data-testid="stForm"] {padding:26px 20px;}
}
</style>
""",
        unsafe_allow_html=True,
    )
    with st.form("login"):
        st.markdown(
            '<div class="login-head">'
            '<svg width="56" height="56" viewBox="0 0 56 56" fill="none" aria-hidden="true">'
            '<defs><linearGradient id="of-grad" gradientUnits="userSpaceOnUse" spreadMethod="repeat" x1="-56" y1="0" x2="0" y2="0">'
            '<stop offset="0" stop-color="#7dd3fc"/><stop offset="0.35" stop-color="#38bdf8"/>'
            '<stop offset="0.6" stop-color="#bae6fd"/><stop offset="0.8" stop-color="#0ea5e9"/>'
            '<animate attributeName="x1" values="-56;0" dur="3s" repeatCount="indefinite"/>'
            '<animate attributeName="x2" values="0;56" dur="3s" repeatCount="indefinite"/>'
            '</linearGradient></defs>'
            '<path d="M14 50V16l10-8v42" stroke="url(#of-grad)" stroke-width="3" stroke-linejoin="round"/>'
            '<path d="M24 50V24l14-10 14 10v26" stroke="url(#of-grad)" stroke-width="3" stroke-linejoin="round"/>'
            '<path d="M32 50V38h8v12" stroke="url(#of-grad)" stroke-width="3" stroke-linejoin="round"/>'
            '</svg>'
            '<div class="login-h">Panel właściciela</div>'
            '<p>Login to adres obiektu</p></div>',
            unsafe_allow_html=True,
        )
        login = st.text_input("Adres / login")
        password = st.text_input("Hasło", type="password")
        submitted = st.form_submit_button("Zaloguj się", use_container_width=True)
    if submitted:
        owners = load_owners()
        entry = owners.get(login_key(login))
        password_ok = entry is not None and hmac.compare_digest(
            password.encode(), entry["password"].encode())
        if password_ok:
            st.session_state["authed"] = True
            st.session_state["owner_login"] = login.strip()
            # Adresy wszystkich logowań z tą samą grupą (ten sam właściciel).
            addresses = dict(entry["addresses"])
            if entry.get("group"):
                for other in owners.values():
                    if other is not entry and other.get("group") == entry["group"]:
                        addresses.update(other["addresses"])
            st.session_state["owner_addresses"] = addresses
            st.session_state["owner_min_date"] = entry["min_date"]
            st.session_state["owner_max_date"] = entry["max_date"]
            st.rerun()
        else:
            st.error("Nieprawidłowy login lub hasło")
    st.markdown(
        '<div class="of-brand-wrap"><div class="of-brand">OverFlow</div>'
        '<div class="of-copy">© 2026 OverFlow • System zarządzania obiektami</div></div>',
        unsafe_allow_html=True,
    )
    return False


def build_matrix(values, cutoff=None):
    """values: {nazwa pokoju: [12 kwot]} -> miesiące w wierszach, kolumna Razem, wiersz łączny.
    cutoff: data graniczna (np. 20.12.2026) — przy grudniu dopisujemy, do kiedy są dane."""
    short = {" ".join(name.split()[:2]): vals for name, vals in values.items()}
    index = list(MONTHS_PL)
    if cutoff is not None:
        index[11] = f"{MONTHS_PL[11]} *"
    df = pd.DataFrame(short, index=index)
    df.index.name = "Miesiąc"
    if len(values) > 1:
        df[ALL_LABEL] = df.sum(axis=1)
    df.loc["Razem za rok"] = df.sum()
    return df


def show_matrix(values, heading, cutoff=None):
    df = build_matrix(values, cutoff)
    if cutoff is not None:
        st.caption(f"* Grudzień: dane do {cutoff:%d.%m.%Y} włącznie.")
    room_cols = [c for c in df.columns if c != ALL_LABEL]
    year_totals = df.loc["Razem za rok", room_cols]
    # Najlepszy pokój tylko przy kilku apartamentach; przy jednym mieszkaniu nie pokazujemy
    best_room = year_totals.idxmax() if len(room_cols) > 1 and year_totals.max() > 0 else None
    # Przy jednym apartamencie wyróżniamy najlepszy miesiąc żółtym
    best_cell = None
    if len(room_cols) == 1:
        month_vals = df.loc[[i for i in df.index if i != "Razem za rok"], room_cols[0]]
        if month_vals.max() > 0:
            best_cell = (month_vals.idxmax(), room_cols[0])

    def highlight(frame):
        styles = pd.DataFrame("", index=frame.index, columns=frame.columns)
        if best_room:
            styles.loc[:, best_room] = "background-color: #ffe08a; color: #1f2937; font-weight: bold;"
        if best_cell:
            styles.loc[best_cell[0], best_cell[1]] = "background-color: #ffe08a; color: #1f2937; font-weight: bold;"
        if ALL_LABEL in frame.columns:
            month_rows = [i for i in frame.index if i != "Razem za rok"]
            totals = frame.loc[month_rows, ALL_LABEL]
            if totals.max() > 0:
                styles.loc[totals.idxmax(), ALL_LABEL] = "background-color: #ffd8a8; color: #1f2937; font-weight: bold;"
        styles.loc["Razem za rok", :] = "background-color: #d4edda; color: #1f2937; font-weight: bold;"
        if ALL_LABEL in frame.columns:
            styles.loc["Razem za rok", ALL_LABEL] = "background-color: #6fbf86; color: #1f2937; font-weight: bold;"
        styles = styles.mask(frame == 0, "")  # zera bez podświetlenia
        return styles

    st.subheader(heading)
    st.dataframe(
        df.style.format(fmt_money).apply(highlight, axis=None),
        use_container_width=True,
        height=(len(df) + 1) * 35 + 3,
    )
    if best_room:
        st.caption(f"Najlepszy pokój za rok: {best_room} (wyróżniony żółtym). "
                   "Zielony wiersz to suma za rok. Pomarańczowa komórka w kolumnie Razem to najlepszy miesiąc.")


def show_rooms_table(units):
    values = {
        u["info"]["title"]: [m["suma"] for m in monthly_summary([u], u["days"]).values()]
        for u in units
    }
    show_matrix(values, "Przychód według pokojów")


def history_years(login):
    """Dla adresu Wieniawskiego tylko historia 2026, dla pozostałych 2025–2026."""
    return (2026,) if login_key(login).startswith("wieniawskiego") else OLD_YEARS


def show_old_history(history, years=OLD_YEARS):
    cutoff = st.session_state.get("owner_max_date")  # właściciel z max_date: grudzień tylko do tej daty
    for year in sorted(years, reverse=True):
        if history[year]:
            show_matrix(history[year], f"Przychód {year}", cutoff if year == 2026 else None)

    rows = [
        {"Miesiąc": MONTHS_PL[m], "Rok": str(year),
         "Dochód": sum(values[m] for values in history[year].values())}
        for year in years if history[year]
        for m in range(12)
    ]
    chart_df = pd.DataFrame(rows)
    base = alt.Chart(chart_df).encode(
        x=alt.X("Miesiąc:N", sort=MONTHS_PL, axis=alt.Axis(labelAngle=-45, title=None)),
        xOffset="Rok:N",
        y=alt.Y("Dochód:Q", title="zł", scale=alt.Scale(domainMin=0)),
        color=alt.Color("Rok:N", legend=alt.Legend(title=None),
                        scale=alt.Scale(domain=[str(y) for y in years],
                                        range=["#c9d7f7", "#2f6fed"][len(OLD_YEARS) - len(years):])),
        tooltip=[alt.Tooltip("Miesiąc:N"), alt.Tooltip("Rok:N"),
                 alt.Tooltip("Dochód:Q", format=",.2f", title="Dochód, zł")],
    )
    st.altair_chart(base.mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
                    .properties(height=320), use_container_width=True)
    st.caption("Dane z arkuszy historycznych (wiersze sum miesięcznych).")


def show_history_from(units, start):
    """Przychód według pokojów od daty start do końca roku przed YEAR (dane z Doby)."""
    months = [(y, m) for y in range(start.year, YEAR) for m in range(1, 13)
              if datetime.date(y, m, 1) >= start.replace(day=1)]
    columns = {}
    for u in units:
        revenue = {k: 0.0 for k in months}
        for d in u["hist_days"]:
            key = (d["date"].year, d["date"].month)
            if d["kind"] == "booked" and key in revenue:
                revenue[key] += d["price"]
        # Gdy arkusz ma wiersz SUMA dla miesiąca, przychód bierzemy z niego.
        sheet_sums = {} if u["info"].get("limited") else u["info"].get("monthly_ym", {})
        for k in months:
            if k in sheet_sums:
                revenue[k] = sheet_sums[k]["suma"]
        columns[u["info"]["title"]] = [revenue[k] for k in months]
    df = pd.DataFrame(columns, index=[f"{MONTHS_PL[m - 1]} {y}" for y, m in months])
    df.index.name = "Miesiąc"
    if len(units) > 1:
        df[ALL_LABEL] = df.sum(axis=1)
    df.loc[f"Razem od {start:%d.%m.%Y}"] = df.sum()
    total_row = df.index[-1]
    room_cols = [c for c in df.columns if c != ALL_LABEL]
    year_totals = df.loc[total_row, room_cols]
    best_room = year_totals.idxmax() if year_totals.max() > 0 else None
    month_rows = [i for i in df.index if i != total_row]

    def highlight(frame):
        styles = pd.DataFrame("", index=frame.index, columns=frame.columns)
        if best_room:
            styles.loc[:, best_room] = "background-color: #ffe08a; color: #1f2937; font-weight: bold;"
        if ALL_LABEL in frame.columns and frame.loc[month_rows, ALL_LABEL].max() > 0:
            styles.loc[frame.loc[month_rows, ALL_LABEL].idxmax(), ALL_LABEL] = (
                "background-color: #ffd8a8; color: #1f2937; font-weight: bold;")
        styles.loc[total_row, :] = "background-color: #d4edda; color: #1f2937; font-weight: bold;"
        if ALL_LABEL in frame.columns:
            styles.loc[total_row, ALL_LABEL] = "background-color: #6fbf86; color: #1f2937; font-weight: bold;"
        styles = styles.mask(frame == 0, "")  # zera bez podświetlenia
        return styles

    period_days = (datetime.date(YEAR, 1, 1) - start).days
    all_days = [d for u in units for d in u["hist_days"]]
    booked = [d for d in all_days if d["kind"] == "booked"]
    owner = sum(1 for d in all_days if d["kind"] == "owner")
    available = period_days * len(units) - owner
    revenue = sum(d["price"] for d in booked)

    st.subheader(f"Statystyka od {start:%d.%m.%Y}")
    k1, k2, k3 = st.columns(3)
    k1.metric("Przychód", fmt_money(revenue))
    k2.metric("Obłożenie", f"{100 * len(booked) / available:.2f}%" if available else "—")
    k3.metric("Średnia cena za noc", fmt_money(revenue / len(booked)) if booked else "—")
    st.subheader(f"Przychód od {start:%d.%m.%Y}")
    st.dataframe(df.style.format(fmt_money).apply(highlight, axis=None),
                 use_container_width=True, height=(len(df) + 1) * 35 + 3)
    st.caption("Dane z arkusza Doby (rok przed bieżącym). "
               + (f"Najlepszy pokój: {best_room} (żółty). " if best_room else "")
               + "Zielony wiersz to suma od daty. Pomarańczowa komórka w kolumnie Razem to najlepszy miesiąc.")


def _fragment(**kwargs):
    # Фрагмент перерисовывает только панель по таймеру (нужен Streamlit 1.37+).
    return st.fragment(**kwargs) if hasattr(st, "fragment") else (lambda f: f)


@_fragment(run_every=60)  # кеш данных живёт 5 мин; проверяем раз в минуту
def show_panel():
    st.sidebar.title("Panel właściciela")
    if st.sidebar.button("Wyloguj się"):
        st.session_state["authed"] = False
        st.rerun()

    addresses = st.session_state["owner_addresses"]
    min_d = st.session_state.get("owner_min_date")
    max_d = st.session_state.get("owner_max_date")

    def in_range(day):
        return (min_d is None or day >= min_d) and (max_d is None or day <= max_d)
    show_hist = min_d is None  # właściciel z min_date widzi tylko przyszłe dni, bez historii
    # Właściciel z min_date w grudniu 2026: zakładka z przychodem za grudzień od tej daty
    show_rev26 = min_d is not None and min_d.year == 2026 and min_d.month == 12
    if len(addresses) > 1:
        address = st.selectbox("Adres", options=list(addresses), key="owner_address",
                               label_visibility="collapsed")
    else:
        address = next(iter(addresses))

    if st.button("🔄 Odśwież dane", key="refresh_data"):
        # Сбрасываем кеш всех загрузок, чтобы подтянуть актуальный лист.
        st.cache_data.clear()

    with st.spinner("Pobieranie danych..."):
        grid, fetched_at = load_grid()

    history_from = addresses[address]["history_from"]
    units_data = []
    for sheet_name in addresses[address]["units"]:
        c = find_block_start(grid, sheet_name)
        if c is None:
            st.error(f"Nie znaleziono apartamentu «{short_title(sheet_name)}» w arkuszu Doby.")
            return
        info, days = load_unit(grid, c, short_title(sheet_name))
        days = [d for d in days if in_range(d["date"])]
        info["limited"] = min_d is not None or max_d is not None
        extra = EXTRA_HISTORY.get(sheet_name)
        if history_from and extra:
            hgrid = load_extra_sheet(extra["spreadsheet_id"], extra["sheet"])
            hc = find_block_start(hgrid, extra["title"], prefix=True)
            if hc is None:
                st.error(f"Nie znaleziono apartamentu «{extra['title']}» w arkuszu historii.")
                return
            # Do daty «until» z arkusza historii, od niej z głównego arkusza Doby
            hist_days = (load_history(hgrid, hc, history_from, extra["until"])
                         + load_history(grid, c, extra["until"]))
        else:
            hist_days = (load_history(grid, c, history_from)
                         if history_from else [])
        cal_days = [d for d in load_history(grid, c, CAL_START) if in_range(d["date"])]
        hist_days = [d for d in hist_days if in_range(d["date"])]
        if not show_hist:
            hist_days = []
        units_data.append({"info": info, "days": days, "stays": build_stays(days),
                           "hist_days": hist_days, "cal_days": cal_days})

    options = [u["info"]["title"] for u in units_data]
    if len(options) > 1:
        options.append(ALL_LABEL)
    # Domyślnie wszystkie pokoje (Razem), gdy właściciel ma więcej niż jedno mieszkanie.
    default_index = options.index(ALL_LABEL) if ALL_LABEL in options else 0
    choice = st.selectbox("Mieszkanie", options=options, index=default_index,
                          label_visibility="collapsed")
    selected = units_data if choice == ALL_LABEL else [
        u for u in units_data if u["info"]["title"] == choice
    ]
    days = [d for u in selected for d in u["days"]]
    stays = [s for u in selected for s in u["stays"]]

    st.markdown(f"#### 📊 {choice}")
    st.caption(f"Rezerwacje {YEAR} (stan na {today_pl().strftime('%d.%m.%Y')})"
               f" · Dane z {fetched_at:%H:%M}")

    # Bieżący miesiąc: przychód i rezerwacje wybranych mieszkań od razu po wejściu.
    today = today_pl()
    if CAL_START <= today < datetime.date(YEAR + 1, 1, 1):
        now = calendar_metrics(selected, today.year, today.month)
        card = st.container(border=True)
        cm1, cm2 = card.columns(2)
        ym = (today.year, today.month)
        other_ym = shift_ym(ym, -1)  # porównujemy tylko z poprzednim miesiącem
        cm1.metric(f"Dochód — {MONTHS_PL[today.month - 1]} {today.year}", fmt_money(now["suma"]))
        cm2.metric("Rezerwacje w tym miesiącu", now["bookings"])
        if in_cal_range(other_ym):
            # Pod każdą cyfrą: wartość z wybranego miesiąca i różnica do niego.
            other = calendar_metrics(selected, *other_ym)
            other_name = MONTHS_PL[other_ym[1] - 1]
            diff = now["suma"] - other["suma"]
            sign = "+" if diff >= 0 else "−"
            def arrow(value, text):
                # Zielona strzałka w górę, czerwona w dół, szary znak równości.
                if value > 0:
                    return f":green[▲ {text}]"
                if value < 0:
                    return f":red[▼ {text}]"
                return "＝ bez zmian"

            cm1.caption(f"{other_name}: {fmt_money(other['suma'])} · "
                        f"{arrow(diff, fmt_money(abs(diff)))}")
            b_diff = now["bookings"] - other["bookings"]
            cm2.caption(f"{other_name}: {other['bookings']} · "
                        f"{arrow(b_diff, f'{abs(b_diff)} rez.')}")


        # Słupki: poprzedni, bieżący i następny miesiąc (tylko te w zakresie kalendarza).
        bars = []
        for bar_ym in (shift_ym(ym, -1), ym):
            if in_cal_range(bar_ym):
                m_sum = now if bar_ym == ym else calendar_metrics(selected, *bar_ym)
                bars.append({"Miesiąc": f"{MONTHS_PL[bar_ym[1] - 1]} {bar_ym[0]}",
                             "Dochód": m_sum["suma"], "bieżący": bar_ym == ym})
        if len(bars) > 1:
            for b in bars:
                b["Etykieta"] = f"{b['Dochód']:,.0f} zł".replace(",", " ")
            bar_df = pd.DataFrame(bars)
            base = alt.Chart(bar_df).encode(
                x=alt.X("Miesiąc:N", sort=None, axis=alt.Axis(labelAngle=0, title=None)),
                y=alt.Y("Dochód:Q", axis=None, scale=alt.Scale(domainMin=0)),
            )
            bar_layer = base.mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
                color=alt.condition(alt.datum["bieżący"], alt.value("#2f6fed"),
                                     alt.value("#c9d7f7")),
                tooltip=["Miesiąc", "Etykieta"])
            label_layer = base.mark_text(dy=-8, fontWeight="bold", color="#e5e7eb").encode(
                text="Etykieta:N")
            st.altair_chart((bar_layer + label_layer).properties(height=160),
                            use_container_width=True)

        # Suma za rok: wybór roku (bieżący i lata z historii dla tego adresu).
        top_old = old_history(selected)
        year_options = [YEAR] + sorted((y for y in OLD_YEARS if y in history_years(address)),
                                       reverse=True)
        # Domyślnie bieżący rok (jeśli jest w wyborze), a nie rok planowania YEAR.
        today_year = today_pl().year
        default_year = today_year if today_year in year_options else YEAR
        if hasattr(st, "pills"):
            year_pick = st.pills("Rok", year_options, default=default_year, key="year_pick",
                                 format_func=str, label_visibility="collapsed") or default_year
        else:
            year_pick = st.radio("Rok", year_options, index=year_options.index(default_year),
                                 horizontal=True, key="year_pick",
                                 label_visibility="collapsed")
        if year_pick == YEAR:
            # Tak samo jak w zakładce miesięcznej.
            year_total = sum(monthly_summary(selected, days)[m]["suma"] for m in range(1, 13))
        else:
            # Lata z historii: te same wartości, co w tabeli historii.
            year_total = sum(sum(values) for values in top_old[year_pick].values())
        st.metric(f"Razem za {year_pick}", fmt_money(year_total))

    info_table = pd.DataFrame([
        {
            "Apartament": u["info"]["title"],
            "Zameldowanie": u["info"]["check_in"] or "—",
            "Wymeldowanie": u["info"]["check_out"] or "—",
            "Booking Link": u["info"]["link"] or None,
        }
        for u in selected
    ])
    st.dataframe(info_table, hide_index=True, use_container_width=True,
                 column_config={"Booking Link": st.column_config.LinkColumn("Booking Link", display_text="Otwórz link")})

    old_hist = old_history(selected)
    old_years = history_years(address)
    has_old = show_hist and any(old_hist[y] for y in old_years)
    show_calendar = choice != ALL_LABEL
    # Właściciel z max_date widzi tylko miesiące do tej daty i bez zakładek za cały 2027 rok.
    cal_months = [ym for ym in CAL_MONTHS if max_d is None or datetime.date(ym[0], ym[1], 1) <= max_d]
    show_year_tabs = max_d is None
    cal_title = (f"Kalendarz {cal_months[0][0]}" if cal_months[0][0] == cal_months[-1][0]
                 else f"Kalendarz {cal_months[0][0]}–{cal_months[-1][0]}")
    month = None  # wybrany miesiąc z kalendarza; w trybie Razem brak podświetlenia
    # Kolejność zakładek: do 2026 pierwsza Historia; od 2027 pierwsza Przychód bieżącego roku.
    history_first = has_old and today_pl().year in OLD_YEARS
    year_first = not history_first and show_year_tabs
    old_label = f"🕰️ Historia {old_years[0]}" + (f"–{old_years[-1]}" if len(old_years) > 1 else "")
    spec = []  # (klucz, etykieta) w kolejności wyświetlania
    if history_first:
        spec.append(("old", old_label))
    if year_first:
        spec += [("month", f"📅 Przychód najem brutto {YEAR}"), ("stats", f"📈 Statystyka {YEAR}")]
    if show_rev26:
        spec.append(("rev", "📅 Przychód najem brutto 2026"))  # dla ograniczonych od grudnia
    if show_calendar:
        spec.append(("cal", f"🗓️ {cal_title}"))
    if not year_first:
        if show_year_tabs:
            spec += [("month", f"📅 Przychód najem brutto {YEAR}"), ("stats", f"📈 Statystyka {YEAR}")]
        else:
            spec += [("month", "📅 Przychód najem brutto 2026"), ("stats", "📈 Statystyka 2026")]
    if has_old and not history_first:
        spec.append(("old", old_label))
    if history_from and show_hist:
        spec.append(("hist", f"📈 Statystyka {history_from.year} od {history_from:%d.%m.%Y}"))
    tab_objs = dict(zip([k for k, _ in spec], st.tabs([v for _, v in spec])))
    tab_old = tab_objs.get("old")
    tab_rev = tab_objs.get("rev")
    tab_cal = tab_objs.get("cal")
    tab_month = tab_objs["month"]
    tab_stats = tab_objs["stats"]
    tab_hist = tab_objs.get("hist")

    if show_calendar:
        with tab_cal:
            today_ym = (today_pl().year, today_pl().month)
            if "cal_ym" not in st.session_state:
                st.session_state["cal_ym"] = today_ym if today_ym in cal_months else cal_months[0]
            current = cal_months.index(st.session_state["cal_ym"])
            st.markdown(
                """
<style>
div[data-testid="stHorizontalBlock"]:has(.st-key-cal_prev) {
    flex-wrap: nowrap !important;
    align-items: center;
    gap: 0.4rem;
}
div[data-testid="stHorizontalBlock"]:has(.st-key-cal_prev) > div[data-testid="stColumn"] {
    width: auto !important;
    min-width: 0 !important;
    flex: 1 1 0 !important;
}
div[data-testid="stHorizontalBlock"]:has(.st-key-cal_prev) > div[data-testid="stColumn"]:nth-child(2) {
    flex: 2 1 0 !important;
}
div[data-testid="stHorizontalBlock"]:has(.st-key-cal_prev) button p {
    font-size: 0.85rem;
    white-space: nowrap;
}
</style>
                """,
                unsafe_allow_html=True,
            )
            prev_label = (f"← {MONTHS_PL[cal_months[current - 1][1] - 1]}"
                          if current > 0 else " ")
            next_label = (f"{MONTHS_PL[cal_months[current + 1][1] - 1]} →"
                          if current < len(cal_months) - 1 else " ")
            prev_col, pick_col, next_col = st.columns([1, 2, 1])
            prev_col.button(prev_label, key="cal_prev", use_container_width=True,
                            disabled=current == 0, on_click=shift_cal_month, args=(-1, cal_months))
            pick_col.selectbox(
                "Miesiąc",
                options=cal_months,
                key="cal_ym",
                label_visibility="collapsed",
                format_func=lambda ym: f"{MONTHS_PL[ym[1] - 1]} {ym[0]}",
            )
            next_col.button(next_label, key="cal_next", use_container_width=True,
                            disabled=current == len(cal_months) - 1,
                            on_click=shift_cal_month, args=(1, cal_months))
            cal_year, month = st.session_state["cal_ym"]
            if cal_year == YEAR:
                m_sum = monthly_summary(selected, days)[month]
            else:
                m_sum = calendar_metrics(selected, cal_year, month)
            if not m_sum["bookings"]:
                st.info("Za ten miesiąc broni nie ma.")
            k1, k2 = st.columns(2)
            k1.metric(f"Dochód — {MONTHS_PL[month - 1]} {cal_year}", fmt_money(m_sum["suma"]))
            k2.metric("Rezerwacje", m_sum["bookings"])
            k3, k4 = st.columns(2)
            k3.metric("Obłożenie", f"{m_sum['ob']:.2f}%")
            k4.metric("Średnia cena za noc", fmt_money(m_sum["avg"]) if m_sum["suma"] else "—")
            cal_days = [d for u in selected for d in u["cal_days"] + u["days"]]
            render_calendar(cal_days, cal_year, month)

    if show_year_tabs:
        with tab_month:
            summary = monthly_summary(selected, days)
            year_suma = sum(summary[m]["suma"] for m in range(1, 13))
            year_bookings = sum(summary[m]["bookings"] for m in range(1, 13))
            year_metrics = unit_metrics(days)
            year_nights = year_metrics["nights"]
            year_ob = (100 * year_nights / year_metrics["available"]
                       if year_metrics["available"] else 0.0)
            year_avg = year_suma / year_nights if year_nights else 0.0
            rows = [
                {
                    "Miesiąc": MONTHS_PL[m - 1],
                    "Suma (dochód)": fmt_money(summary[m]["suma"]),
                    "Średnia za noc": fmt_money(summary[m]["avg"]) if summary[m]["suma"] else "—",
                    "Obłożenie": f"{summary[m]['ob']:.2f}%",
                    "Rezerwacje": summary[m]["bookings"],
                }
                for m in range(1, 13)
            ]
            rows.append({
                "Miesiąc": f"Razem za rok {YEAR}",
                "Suma (dochód)": fmt_money(year_suma),
                "Średnia za noc": fmt_money(year_avg) if year_suma else "—",
                "Obłożenie": f"{year_ob:.2f}%",
                "Rezerwacje": year_bookings,
            })
            table = pd.DataFrame(rows)
            chart_df = pd.DataFrame({
                "Miesiąc": [MONTHS_PL[m - 1] for m in range(1, 13)],
                "Kolejność": list(range(1, 13)),
                "Dochód": [summary[m]["suma"] for m in range(1, 13)],
                "Rezerwacje": [summary[m]["bookings"] for m in range(1, 13)],
                "Obłożenie": [summary[m]["ob"] for m in range(1, 13)],
                "Wybrany": [m == month for m in range(1, 13)],
            })
            base = alt.Chart(chart_df).encode(
                x=alt.X("Miesiąc:N", sort=MONTHS_PL,
                        axis=alt.Axis(labelAngle=-45, title=None)),
                y=alt.Y("Dochód:Q", title="zł", scale=alt.Scale(domainMin=0)),
                color=alt.condition(alt.datum.Wybrany, alt.value("#2f6fed"), alt.value("#c9d7f7")),
                tooltip=[
                    alt.Tooltip("Miesiąc:N"),
                    alt.Tooltip("Dochód:Q", format=",.2f", title="Dochód, zł"),
                    alt.Tooltip("Rezerwacje:Q", title="Rezerwacje"),
                    alt.Tooltip("Obłożenie:Q", format=".2f", title="Obłożenie, %"),
                ],
            )
            bars = base.mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4)
            labels = (base.transform_filter(alt.datum.Dochód > 0)
                      .mark_text(dy=-8, fontSize=11, color="#8b93a5")
                      .encode(text=alt.Text("Dochód:Q", format=",.0f")))
            st.altair_chart((bars + labels).properties(height=320), use_container_width=True)
            if choice == ALL_LABEL:
                show_rooms_table(units_data)
            else:
                render_html_table(table, highlight_last=True)

        with tab_stats:
            render_extended_stats(selected, show_per_unit=(choice == ALL_LABEL))

    else:
        # Właściciel z max_date: przychód i statystyka za 2026 z tych samych miesięcznych danych co historia.
        rev2026 = old_hist.get(2026, {})
        with tab_month:
            if not rev2026:
                st.info("Brak danych za 2026 rok.")
            else:
                cols = {" ".join(t.split()[:2]): v for t, v in rev2026.items()}  # krótkie nazwy kolumn
                if len(cols) > 1:
                    cols[ALL_LABEL] = [sum(v[i] for v in rev2026.values()) for i in range(12)]
                df26 = pd.DataFrame(cols, index=[f"{MONTHS_PL[i]} 2026" for i in range(12)])
                df26.index.name = "Miesiąc"
                # Wiersz łączny za rok pod miesiącami
                df26.loc["Razem za rok"] = df26.sum()
                disp = df26.apply(lambda col: col.map(fmt_money)).reset_index()
                # Lepszy miesiąc w roku w każdym apartamencie — żółtym (wiersze tabeli liczone od 0)
                best = set()
                for col in df26.columns:
                    if col == ALL_LABEL:
                        continue
                    vals = df26[col].values[:12]
                    if len(vals) and vals.max() > 0:
                        best.add((int(vals.argmax()), df26.columns.get_loc(col) + 1))
                last_row = df26.shape[0] - 1
                grand = {(last_row, df26.shape[1])}  # suma roczna w prawym dolnym rogu — mocniej
                render_html_table(disp, highlight_last=True, best_cells=best, strong_cells=grand)  # wszystkie miesiące bez przewijania
                st.caption(f"Dane do {max_d:%d.%m.%Y} włącznie.")
        with tab_stats:
            if not rev2026:
                st.info("Brak danych za 2026 rok.")
            else:
                total = [sum(v[i] for v in rev2026.values()) for i in range(12)]
                best = max(range(12), key=lambda i: total[i])
                k1, k2, k3 = st.columns(3)
                k1.metric("Przychód 2026", fmt_money(sum(total)))
                k2.metric("Najlepszy miesiąc", MONTHS_PL[best])
                k3.metric("Przychód w tym miesiącu", fmt_money(total[best]))
                st.bar_chart(pd.Series(total, index=MONTHS_PL, name="Dochód"))
                st.caption(f"Dane do {max_d:%d.%m.%Y} włącznie.")
    if has_old:
        with tab_old:
            show_old_history(old_hist, old_years)

    if history_from and show_hist:
        with tab_hist:
            show_history_from(selected, history_from)

    if show_rev26:
        with tab_rev:
            per_unit = []
            for u in selected:
                dec = [d for d in u["cal_days"]
                       if d["date"].year == 2026 and d["date"].month == 12
                       and d["kind"] == "booked" and "blokada" not in d["portal"].lower()]
                per_unit.append((" ".join(u["info"]["title"].split()[:2]),
                                 len(dec), sum(d["price"] for d in dec)))
            # Tabela: wiersze = Noce / Dochód, kolumny = apartamenty (+ Razem)
            table = {"Grudzień 2026": ["Noce", "Dochód"]}
            for short, nights, revenue in per_unit:
                table[short] = [nights, fmt_money(revenue)]
            if len(per_unit) > 1:
                table["Razem"] = [sum(n for _, n, _ in per_unit),
                                  fmt_money(sum(r for _, _, r in per_unit))]
            disp = pd.DataFrame(table)
            # Kilka apartamentów: apartament z najwyższym przychodem w grudniu — cała kolumna żółtym
            best_cells = set()
            if len(per_unit) > 1:
                revenues = [r for _, _, r in per_unit]
                if max(revenues) > 0:
                    best_col = revenues.index(max(revenues)) + 1
                    best_cells = {(0, best_col), (1, best_col)}
            render_html_table(disp, best_cells=best_cells)
            st.caption(f"Grudzień 2026, dane od {min_d:%d.%m.%Y}"
                       + (f" do {max_d:%d.%m.%Y}" if max_d else "") + " włącznie.")

    st.markdown(
        "<div style='font-size:12px;color:#888;margin-top:20px'>Kwoty podane według cen z tabeli.</div>",
        unsafe_allow_html=True,
    )


if check_login():
    show_panel()

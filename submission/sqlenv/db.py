"""Small shop database (SQLite, in-memory), fully determined by a seed.

Same seed -> same rows. Different seeds share the schema and the value
vocabulary (cities, categories, statuses) but not the rows, which is what
lets the verifier re-run a query on hidden "variant" databases.
"""
import os
import random
import sqlite3
from datetime import date, timedelta

CITIES = ["Ha Noi", "Hai Phong", "Da Nang", "Hue", "Can Tho", "TP HCM"]
CATEGORIES = ["dien_tu", "sach", "thoi_trang", "gia_dung", "the_thao"]
# Patch after red team (mutation test): force some equal prices inside a category, otherwise
# "second highest DISTINCT price" and "second highest price" give the same answer and
# a query that forgets DISTINCT passes. LAB19_PRICE_TIES=0 reproduces the old data.
PRICE_TIES = os.environ.get("LAB19_PRICE_TIES", "1") != "0"
STATUSES = ["hoan_thanh", "da_huy", "dang_giao"]
FIRST = ["An", "Binh", "Chi", "Dung", "Giang", "Ha", "Khoa", "Lan", "Minh", "Nam",
         "Oanh", "Phuc", "Quang", "Son", "Trang", "Uyen", "Vy", "Yen"]
LAST = ["Nguyen", "Tran", "Le", "Pham", "Hoang", "Vu", "Dang", "Bui"]
PRODUCTS = {
    "dien_tu": ["Tai nghe", "Chuot", "Ban phim", "Sac du phong", "Loa"],
    "sach": ["Tieu thuyet", "Sach nau an", "Tu dien", "Truyen tranh", "Sach lap trinh"],
    "thoi_trang": ["Ao thun", "Quan jean", "Mu luoi trai", "Tat", "Ao khoac"],
    "gia_dung": ["Noi com", "Am dun", "Chao", "Binh nuoc", "Dao"],
    "the_thao": ["Bong da", "Vot cau long", "Tham yoga", "Ta tay", "Giay chay"],
}

SCHEMA = """\
CREATE TABLE khach_hang (
  id INTEGER PRIMARY KEY,
  ten TEXT NOT NULL,
  thanh_pho TEXT,            -- co the NULL; gia tri: 'Ha Noi','Hai Phong','Da Nang','Hue','Can Tho','TP HCM'
  ngay_dang_ky TEXT NOT NULL -- 'YYYY-MM-DD'
);
CREATE TABLE san_pham (
  id INTEGER PRIMARY KEY,
  ten TEXT NOT NULL,
  danh_muc TEXT NOT NULL,    -- 'dien_tu','sach','thoi_trang','gia_dung','the_thao'
  gia INTEGER NOT NULL       -- don gia, nghin dong
);
CREATE TABLE don_hang (
  id INTEGER PRIMARY KEY,
  khach_hang_id INTEGER NOT NULL REFERENCES khach_hang(id),
  ngay TEXT NOT NULL,        -- 'YYYY-MM-DD', trong nam 2025
  trang_thai TEXT NOT NULL   -- 'hoan_thanh','da_huy','dang_giao'
);
CREATE TABLE chi_tiet_don (
  don_hang_id INTEGER NOT NULL REFERENCES don_hang(id),
  san_pham_id INTEGER NOT NULL REFERENCES san_pham(id),
  so_luong INTEGER NOT NULL
);
"""


def _rand_date(rng, start, end):
    return (start + timedelta(days=rng.randint(0, (end - start).days))).isoformat()


def build_db(seed: int, edge: bool = False) -> sqlite3.Connection:
    """edge=True: a hidden "edge-case" DB (patch after the mutation test): few orders
    (so some months are empty), quantities 1-2 (so totals tie), only ~12 distinct
    order dates (so one customer often has two orders on the same day)."""
    rng = random.Random(seed)
    con = sqlite3.connect(":memory:")
    con.executescript(SCHEMA)

    n_cust = rng.randint(24, 34)
    for i in range(1, n_cust + 1):
        city = None if rng.random() < 0.12 else rng.choice(CITIES)
        name = f"{rng.choice(LAST)} {rng.choice(FIRST)}"
        con.execute("INSERT INTO khach_hang VALUES (?,?,?,?)",
                    (i, name, city, _rand_date(rng, date(2023, 1, 1), date(2025, 6, 30))))

    pid = 0
    for cat, names in PRODUCTS.items():
        prices = []
        for name in rng.sample(names, rng.randint(3, 5)):
            pid += 1
            price = rng.randrange(20, 2000, 5)
            if PRICE_TIES and prices and rng.random() < 0.35:
                price = max(prices)            # tie with the current top price
            prices.append(price)
            con.execute("INSERT INTO san_pham VALUES (?,?,?,?)", (pid, name, cat, price))

    # ~20% of customers never order, so anti-join questions are non-trivial
    buyers = rng.sample(range(1, n_cust + 1), int(n_cust * rng.uniform(0.7, 0.85)))
    # some products are never sold, so "unsold products" questions are non-trivial
    sellable = rng.sample(range(1, pid + 1), int(pid * rng.uniform(0.75, 0.9)))
    n_orders = rng.randint(18, 30) if edge else rng.randint(70, 110)
    edge_days = [_rand_date(rng, date(2025, 1, 1), date(2025, 12, 31)) for _ in range(12)] if edge else []
    for oid in range(1, n_orders + 1):
        status = rng.choices(STATUSES, weights=[0.65, 0.15, 0.20])[0]
        con.execute("INSERT INTO don_hang VALUES (?,?,?,?)",
                    (oid, rng.choice(buyers[:8] if edge else buyers),
                     rng.choice(edge_days) if edge else _rand_date(rng, date(2025, 1, 1), date(2025, 12, 31)),
                     status))
        for p in rng.sample(sellable, rng.randint(1, 4)):
            con.execute("INSERT INTO chi_tiet_don VALUES (?,?,?)", (oid, p, rng.randint(1, 2) if edge else rng.randint(1, 5)))
    con.commit()
    return con

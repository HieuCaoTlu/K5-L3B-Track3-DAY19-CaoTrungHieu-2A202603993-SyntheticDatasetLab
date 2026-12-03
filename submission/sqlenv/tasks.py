"""Question templates. Each returns (template_id, question_vi, reference_sql, ordered).

Parameters are drawn only from the shared vocabulary (cities, categories, months,
statuses), never from the rows of one DB, so the same question is meaningful on
the hidden variant databases too. `ordered=True` means the question fixes the row
order (with an explicit tie-break), and the verifier compares row order.
"""
from .db import CATEGORIES, CITIES, STATUSES

REVENUE = "ct.so_luong * sp.gia"
STATUS_VI = {"hoan_thanh": "hoan_thanh (da hoan thanh)", "da_huy": "da_huy (da huy)",
             "dang_giao": "dang_giao (dang giao)"}


def t_count_city(r):
    c = r.choice(CITIES)
    return (f"Co bao nhieu khach hang o thanh pho '{c}'? Tra ve mot so.",
            f"SELECT COUNT(*) FROM khach_hang WHERE thanh_pho = '{c}'", False)


def t_orders_status_month(r):
    s, m = r.choice(STATUSES), r.randint(1, 12)
    return (f"Dem so don hang co trang thai {STATUS_VI[s]} dat trong thang {m}/2025. Tra ve mot so.",
            f"SELECT COUNT(*) FROM don_hang WHERE trang_thai = '{s}' AND strftime('%m', ngay) = '{m:02d}'", False)


def t_revenue_category(r):
    c = r.choice(CATEGORIES)
    return (f"Tinh tong doanh thu (so_luong * gia) cua cac san pham danh muc '{c}' "
            f"trong cac don hang da hoan thanh. Tra ve mot so (0 neu khong co).",
            f"""SELECT COALESCE(SUM({REVENUE}), 0) FROM chi_tiet_don ct
                JOIN san_pham sp ON sp.id = ct.san_pham_id
                JOIN don_hang dh ON dh.id = ct.don_hang_id
                WHERE sp.danh_muc = '{c}' AND dh.trang_thai = 'hoan_thanh'""", False)


def t_top_customers(r):
    n = r.randint(3, 5)
    return (f"Liet ke {n} khach hang chi tieu nhieu nhat (tong so_luong * gia tren cac don da hoan thanh). "
            f"Tra ve 2 cot: ten, tong_chi_tieu; sap xep tong_chi_tieu giam dan, bang nhau thi id khach hang tang dan.",
            f"""SELECT kh.ten, SUM({REVENUE}) AS tong FROM khach_hang kh
                JOIN don_hang dh ON dh.khach_hang_id = kh.id AND dh.trang_thai = 'hoan_thanh'
                JOIN chi_tiet_don ct ON ct.don_hang_id = dh.id
                JOIN san_pham sp ON sp.id = ct.san_pham_id
                GROUP BY kh.id ORDER BY tong DESC, kh.id ASC LIMIT {n}""", True)


def t_never_ordered(r):
    return ("Liet ke id cua cac khach hang chua tung dat don hang nao (bat ky trang thai). "
            "Tra ve 1 cot id, sap xep tang dan.",
            "SELECT id FROM khach_hang WHERE id NOT IN (SELECT khach_hang_id FROM don_hang) ORDER BY id", True)


def t_avg_price(r):
    c = r.choice(CATEGORIES)
    return (f"Gia trung binh cua cac san pham thuoc danh muc '{c}' la bao nhieu? Lam tron 2 chu so thap phan.",
            f"SELECT ROUND(AVG(gia), 2) FROM san_pham WHERE danh_muc = '{c}'", False)


def t_city_counts(r):
    k = r.randint(3, 6)
    return (f"Voi moi thanh pho (bo qua khach hang khong co thanh pho) co it nhat {k} khach hang, "
            f"tra ve 2 cot: thanh_pho, so_khach_hang; sap xep theo ten thanh_pho tang dan.",
            f"""SELECT thanh_pho, COUNT(*) FROM khach_hang WHERE thanh_pho IS NOT NULL
                GROUP BY thanh_pho HAVING COUNT(*) >= {k} ORDER BY thanh_pho""", True)


def t_unsold_products(r):
    return ("Liet ke id cac san pham chua tung xuat hien trong don hang nao co trang thai hoan_thanh. "
            "Tra ve 1 cot id, sap xep tang dan.",
            """SELECT id FROM san_pham WHERE id NOT IN (
                 SELECT ct.san_pham_id FROM chi_tiet_don ct JOIN don_hang dh ON dh.id = ct.don_hang_id
                 WHERE dh.trang_thai = 'hoan_thanh') ORDER BY id""", True)


def t_busiest_month(r):
    s = r.choice(STATUSES)
    return (f"Thang nao cua nam 2025 co nhieu don hang trang thai {STATUS_VI[s]} nhat? "
            f"Tra ve 1 gia tri dang 'YYYY-MM'; neu bang nhau chon thang som nhat.",
            f"""SELECT strftime('%Y-%m', ngay) AS t FROM don_hang WHERE trang_thai = '{s}'
                GROUP BY t ORDER BY COUNT(*) DESC, t ASC LIMIT 1""", False)


def t_multi_category(r):
    k = r.randint(2, 4)
    return (f"Dem so khach hang da mua san pham thuoc it nhat {k} danh muc khac nhau "
            f"(chi tinh don hang da hoan thanh). Tra ve mot so.",
            f"""SELECT COUNT(*) FROM (SELECT dh.khach_hang_id FROM don_hang dh
                JOIN chi_tiet_don ct ON ct.don_hang_id = dh.id JOIN san_pham sp ON sp.id = ct.san_pham_id
                WHERE dh.trang_thai = 'hoan_thanh' GROUP BY dh.khach_hang_id
                HAVING COUNT(DISTINCT sp.danh_muc) >= {k})""", False)


def t_second_price(r):
    c = r.choice(CATEGORIES)
    return (f"Muc gia cao thu hai (tinh theo cac muc gia khac nhau) trong danh muc '{c}' la bao nhieu? Tra ve mot so.",
            f"""SELECT DISTINCT gia FROM san_pham WHERE danh_muc = '{c}' ORDER BY gia DESC LIMIT 1 OFFSET 1""", False)


def t_cancel_rate_city(r):
    c = r.choice(CITIES)
    return (f"Ty le phan tram don hang bi huy (trang_thai = 'da_huy') cua khach hang o '{c}', "
            f"tren tong so don cua khach o '{c}'. Lam tron 2 chu so thap phan (vi du 12.5 nghia la 12.5%).",
            f"""SELECT ROUND(100.0 * SUM(dh.trang_thai = 'da_huy') / COUNT(*), 2) FROM don_hang dh
                JOIN khach_hang kh ON kh.id = dh.khach_hang_id WHERE kh.thanh_pho = '{c}'""", False)


# ---- harder templates, added after the Gemini 3.5 Flash-Lite pilot scored 36/36 on the 12 above ----

SPEND_ALL = f"""SELECT kh.id, COALESCE(SUM({REVENUE}), 0) AS chi FROM khach_hang kh
    LEFT JOIN don_hang dh ON dh.khach_hang_id = kh.id AND dh.trang_thai = 'hoan_thanh'
    LEFT JOIN chi_tiet_don ct ON ct.don_hang_id = dh.id
    LEFT JOIN san_pham sp ON sp.id = ct.san_pham_id GROUP BY kh.id"""


def t_median_price(r):
    c = r.choice(CATEGORIES)
    return (f"Trung vi (median) gia cua cac san pham danh muc '{c}' la bao nhieu? Neu so san pham chan, "
            f"lay trung binh cong hai gia o giua. Tra ve mot so.",
            f"""WITH s AS (SELECT gia, ROW_NUMBER() OVER (ORDER BY gia) AS rn, COUNT(*) OVER () AS n
                FROM san_pham WHERE danh_muc = '{c}')
                SELECT AVG(gia) FROM s WHERE rn IN ((n + 1) / 2, (n + 2) / 2)""", False)


def t_best_growth_month(r):
    return ("Xet doanh thu (so_luong * gia) cua don hang da hoan thanh theo tung thang nam 2025 "
            "(thang khong co doanh thu tinh la 0). Thang nao (tu 2025-02 den 2025-12) co muc TANG doanh thu "
            "lon nhat so voi thang lien truoc? Tra ve 1 gia tri dang 'YYYY-MM'; bang nhau chon thang som nhat.",
            f"""WITH RECURSIVE m(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM m WHERE i < 12),
                rev AS (SELECT CAST(strftime('%m', dh.ngay) AS INTEGER) AS i, SUM({REVENUE}) AS v
                  FROM don_hang dh JOIN chi_tiet_don ct ON ct.don_hang_id = dh.id
                  JOIN san_pham sp ON sp.id = ct.san_pham_id WHERE dh.trang_thai = 'hoan_thanh' GROUP BY i),
                full AS (SELECT m.i, COALESCE(rev.v, 0) AS v FROM m LEFT JOIN rev ON rev.i = m.i),
                d AS (SELECT i, v - LAG(v) OVER (ORDER BY i) AS g FROM full)
                SELECT printf('2025-%02d', i) FROM d WHERE i >= 2 ORDER BY g DESC, i ASC LIMIT 1""", False)


def t_days_to_first_order(r):
    return ("Voi moi khach hang da tung dat it nhat mot don (bat ky trang thai), tinh so ngay tu ngay_dang_ky "
            "den ngay dat don dau tien cua ho (co the am neu don truoc ngay dang ky). Tra ve gia tri trung binh "
            "cua so ngay do tren cac khach hang, lam tron 2 chu so thap phan.",
            """SELECT ROUND(AVG(julianday(f.d) - julianday(kh.ngay_dang_ky)), 2) FROM khach_hang kh
                JOIN (SELECT khach_hang_id, MIN(ngay) AS d FROM don_hang GROUP BY khach_hang_id) f
                ON f.khach_hang_id = kh.id""", False)


def t_above_avg_spenders(r):
    return ("Chi tieu cua mot khach hang = tong so_luong * gia tren cac don da hoan thanh cua ho "
            "(khach chua mua gi co chi tieu 0). Dem so khach hang co chi tieu LON HON muc chi tieu trung binh "
            "cua TAT CA khach hang trong bang khach_hang. Tra ve mot so.",
            f"""WITH s AS ({SPEND_ALL}) SELECT COUNT(*) FROM s WHERE chi > (SELECT AVG(chi) FROM s)""", False)


def t_max_order_gap(r):
    s = r.choice(STATUSES)
    return (f"Chi xet don hang co trang thai {STATUS_VI[s]}. Voi moi khach hang, xet cac cap don lien tiep theo "
            f"ngay; khoang cach lon nhat (so ngay) giua hai don lien tiep cua cung mot khach hang la bao nhieu? "
            f"Tra ve mot so.",
            f"""WITH o AS (SELECT khach_hang_id, ngay, LAG(ngay) OVER (PARTITION BY khach_hang_id ORDER BY ngay) AS p
                FROM don_hang WHERE trang_thai = '{s}')
                SELECT CAST(MAX(julianday(ngay) - julianday(p)) AS INTEGER) FROM o WHERE p IS NOT NULL""", False)


def t_dense_rank_qty(r):
    k = r.randint(2, 3)
    return (f"Xep hang khach hang theo tong so_luong san pham da mua trong cac don da hoan thanh (nhieu hon "
            f"xep tren), dung DENSE_RANK (bang nhau thi cung hang, hang tiep theo khong bi nhay). Liet ke moi khach "
            f"hang co hang <= {k}. Tra ve 2 cot: id khach hang, hang; sap xep theo hang tang dan roi id tang dan.",
            f"""WITH q AS (SELECT dh.khach_hang_id AS id, SUM(ct.so_luong) AS sl FROM don_hang dh
                JOIN chi_tiet_don ct ON ct.don_hang_id = dh.id WHERE dh.trang_thai = 'hoan_thanh'
                GROUP BY dh.khach_hang_id),
                r AS (SELECT id, DENSE_RANK() OVER (ORDER BY sl DESC) AS h FROM q)
                SELECT id, h FROM r WHERE h <= {k} ORDER BY h, id""", True)


def t_first_order_cancelled(r):
    return ("Dem so khach hang ma don hang DAU TIEN cua ho (som nhat theo ngay; cung ngay thi don co id nho hon "
            "la dau tien) co trang thai da_huy. Tra ve mot so.",
            """WITH f AS (SELECT khach_hang_id, trang_thai,
                ROW_NUMBER() OVER (PARTITION BY khach_hang_id ORDER BY ngay, id) AS rn FROM don_hang)
                SELECT COUNT(*) FROM f WHERE rn = 1 AND trang_thai = 'da_huy'""", False)


BASIC = [t_count_city, t_orders_status_month, t_revenue_category, t_top_customers, t_never_ordered,
         t_avg_price, t_city_counts, t_unsold_products, t_busiest_month, t_multi_category,
         t_second_price, t_cancel_rate_city]
HARD = [t_median_price, t_best_growth_month, t_days_to_first_order, t_above_avg_spenders,
        t_max_order_gap, t_dense_rank_qty, t_first_order_cancelled]
TEMPLATES = {f.__name__[2:]: f for f in BASIC + HARD}
HARD_IDS = [f.__name__[2:] for f in HARD]

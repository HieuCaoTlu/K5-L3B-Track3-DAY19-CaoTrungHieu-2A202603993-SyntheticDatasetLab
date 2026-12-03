# LAB 19 · Text-to-SQL có verifier chạy trên DB ẩn

Cao Trung Hiếu · 2A202603993 · nhóm `Humanity` · L3B (làm một mình)

## Task và environment

Model nhận schema của một DB bán hàng SQLite nhỏ (4 bảng: `khach_hang`, `san_pham`, `don_hang`, `chi_tiet_don`) cùng một câu hỏi tiếng Việt, rồi phải viết **một câu SELECT**.

- `reset(seed)` ([sqlenv/env.py](sqlenv/env.py)): sinh DB và câu hỏi từ seed; cùng seed thì cùng task. Seed 0–999 dùng 12 template cơ bản; seed ≥ 1000 dùng 7 template khó (trung vị, `LAG`, `DENSE_RANK`, trung bình có tính cả khách chi 0, đơn đầu tiên…).
- `step(action)`: chạy SQL (chỉ đọc) trên DB model thấy được và trả về các dòng kết quả hoặc lỗi.
- `verify` ([sqlenv/verifier.py](sqlenv/verifier.py)): trả PASS/FAIL kèm mã lý do.

## Verifier kiểm gì

1. Lấy SQL từ khối ```` ```sql ````. Nếu không có khối nào thì chấp nhận cả câu trả lời khi nó là SQL trần bắt đầu bằng `SELECT`/`WITH`.
2. Chỉ một lệnh, chỉ đọc: SQLite authorizer chặn `DELETE`/`ATTACH`/`PRAGMA`…; giới hạn 2 triệu bước VM và ≤ 2000 dòng.
3. So với SQL tham chiếu: cùng số cột, cùng multiset dòng, cùng thứ tự nếu đề có yêu cầu; số được so sau khi làm tròn 2 chữ số.
4. **Chạy lại trên 4 DB ẩn**, model không bao giờ thấy các DB này:
   - 2 DB ngẫu nhiên, có đáp án khác DB chính: bắt các câu trả lời hardcode.
   - 2 DB "biên" (ít đơn nên có tháng trống, số lượng 1–2 nên dễ bằng nhau, nhiều đơn trùng ngày): bắt các câu SQL chỉ đúng vì dữ liệu thấy được không có ca biên.

Mỗi lần kiểm tra đều dựng DB mới, nên không câu SQL nào ghi đè được dữ liệu. Cả 380 lời giải tham chiếu (seed 0–239 và 1000–1139) đều PASS.

## Tự thử lừa verifier ([red_team.py](red_team.py) → `data/red_team*.json`)

**19 exploit viết tay.** v0 là verifier ngây thơ (chỉ chạy trên DB thấy được, so tập hợp dòng); v1 là verifier ở trên. v0 cho lọt 7 exploit: `SELECT <đáp án chép sẵn>` (3 dạng, kể cả dạng không có khối code), trùng dòng, sai thứ tự, và số trả dạng text. v0 còn thực thi `ATTACH` và tạo ra file `pwn.db`. v1 chặn hết, trừ 2 ca mình **cố ý cho qua**: `'7'` so với `7`, và không làm tròn (chênh < 0.005).

**Mutation test.** Lấy 380 SQL tham chiếu, cài 27 loại lỗi nhỏ (26 loại áp dụng được) (bỏ filter, `>=`→`>`, `DENSE_RANK`→`RANK`…), được 860 câu SQL sai. Số câu bị bắt:

| Verifier | Bị bắt / 860 |
|---|---|
| Chỉ DB thấy được | 553 |
| v1 bản đầu (+2 DB ngẫu nhiên) | 621 |
| + vá 1: ép có giá trùng trong danh mục (bỏ `DISTINCT` từng lọt 19/20) | 650 |
| + vá 2: 2 DB biên (`DENSE_RANK`→`ROW_NUMBER` từng lọt 12/20, tháng trống lọt 17/20) | **699** |

Vẫn **lọt 161**. Trong đó 54 do cố ý cho qua (không làm tròn). 40 gần như tương đương trong thực tế: `chi > AVG` thành `>=` lọt 20/20 vì không ai chi đúng bằng trung bình; bỏ tie-break `id` của `ROW_NUMBER` lọt 20/20 dù có DB nhiều đơn trùng ngày. Còn lại là điểm mù thật: thiếu tie-break khi xếp hạng (23), `RANK` thay cho `DENSE_RANK` (11), `>=`→`>` (11)… Điểm chung là chúng chỉ lộ ra khi dữ liệu có hai giá trị bằng nhau đúng ở ranh giới.

**Verifier tự sai một lần.** Khi đọc các mẫu bị loại, mình thấy 6 lượt `max_order_gap` bị FAIL vì trên DB biên không khách nào có 2 đơn huỷ: đáp án tham chiếu là `NULL`, còn model trả `0`. Đề không nói phải trả gì trong trường hợp này, nên đó là lỗi của verifier. Vá: DB biên chỉ được chọn khi đáp án ở đó xác định (khác NULL). Biến `LAB19_EDGE_DBS=0`, `LAB19_DEFINED_EDGE=0`, `LAB19_PRICE_TIES=0` dựng lại được từng phiên bản verifier cũ.

## Số liệu dataset

Model **`gemini-3.5-flash-lite`** (free tier), temperature 0.8, `thinking_level=minimal`. Gồm 76 task (seed 0–47: 4 task/template cơ bản; seed 1000–1027: 4 task/template khó), 4 lượt mỗi task.

| | |
|---|---|
| Lượt sinh | **304** (0 lỗi API, trung bình 0.84 s/lượt) |
| PASS / FAIL | **294 / 10** (96.7%); cơ bản 188/192, khó 106/112 |
| Giữ (`kept.jsonl`) | **148** (sau khi bỏ 146 PASS trùng SQL trong cùng task) |
| Bị loại (`rejected.jsonl`) | 10: `wrong_row_count` 7, `sql_error` 2, `wrong_on_hidden_db` 1 |
| Task | 70 toàn PASS, 6 có cả PASS lẫn FAIL, 0 toàn FAIL → 10 cặp DPO |

Vài mẫu bị loại:
- `multi_category`: `COUNT(DISTINCT …)` kèm `GROUP BY` → 16 dòng thay vì 1.
- `first_order_cancelled`: tham chiếu cột `d.id` không tồn tại.
- `best_growth_month` (t1008): lọc `BETWEEN '2025-02' …` trước khi gọi `LAG`, nên tháng 2 không được so với tháng 1. Câu này đúng trên DB thấy được và chỉ sai trên DB biên.

Pilot trước đó (`data/pilot_*.jsonl`, 78 lượt): cơ bản 36/36, khó 39/42 (chấm lại bằng verifier cuối). Pilot cho thấy 12 template cơ bản quá dễ, nên mình thêm 7 template khó.

**Tính lại** (không cần API, verdict được chấm lại từ câu trả lời thô):
```
pip install -r requirements.txt
python build_dataset.py data/runs_gemini-3.5-flash-lite.jsonl --outdir data/dataset   # in toàn bộ số ở trên
python red_team.py
python generate.py --backend gemini --model gemini-3.5-flash-lite --seeds 0-47 --k 4 --out data/new.jsonl  # sinh lại (cần key)
```

## Còn thiếu / giới hạn

- **Quá dễ với model này.** Pass rate 96.7%, chỉ 6/76 task có tín hiệu PASS/FAIL, nên dữ liệu DPO/RL rất mỏng. Chưa có model thứ hai để so sánh; cần template khó hơn hoặc một model yếu hơn.
- Phần lớn dữ liệu PASS gần như trùng nhau (146/294 lượt PASS trùng SQL), nên độ đa dạng thấp.
- Verifier dựa trên dữ liệu: câu SQL sai nhưng trùng kết quả trên cả 5 DB vẫn PASS (161/860 mutation lọt, xem ở trên). Nó cũng không chấm phong cách hay hiệu năng của SQL.
- Câu hỏi được sinh từ template (19 dạng, tiếng Việt không dấu), chỉ có một schema và một dialect (SQLite). Không phủ câu hỏi mơ hồ hay câu hỏi nhiều lượt.
- Dùng AI coding assistant (Claude Code) để viết code và README. Mọi con số đều do các script trên in ra.

# Team

LAB 19 · Dataset từ environment của bạn. Nhóm 1–3 người · 105 phút trong buổi · nộp 12:45–13:00.

Hai phần: **environment** (task + verifier) và **dataset** (sinh → chấm → lọc). Nộp ba thứ: code, dataset, README một trang. Cách chấm: [RUBRIC.md](RUBRIC.md).

## Thông tin nhóm

- Tên nhóm (`TenNhom`, không dấu, không khoảng trắng): `CaoTrungHieu`
- Lớp: `L3B`
- Nơi nộp (repo, notebook hoặc thư mục; hình thức tự do, miễn người khác mở ra và hiểu được): thư mục [`submission/`](submission/) trong repo này, đọc [`submission/README.md`](submission/README.md) trước
- Task nhóm chọn: Text-to-SQL trên DB SQLite bán hàng nhỏ sinh từ seed; verifier chạy SQL của model (read-only) trên DB thấy được **và 2 DB ẩn**, so với SQL tham chiếu

## Thành viên

Họ tên đầy đủ và MSSV của mọi thành viên. Nhóm một người chỉ điền dòng 1; nhóm hai người để trống dòng 3.

Vai do nhóm tự chia theo hai phần của lab:

- **Environment:** task, `reset` / action / `step`, chỗ model làm việc.
- **Verifier:** code trả PASS hoặc FAIL kèm lý do, và một ca đã thử lừa verifier (kết quả, và cách vá nếu lách được).
- **Dataset và README:** số lượt sinh, số giữ, vài mẫu bị loại kèm lý do, giới hạn còn thiếu.

| STT | Họ và tên | MSSV | Vai |
| --: | --------- | ---- | --- |
|   1 | Cao Trung Hiếu | 2A202603993 | Cả ba phần: environment, verifier + red team, dataset + README |
|   2 |           |      |     |
|   3 |           |      |     |

## Cá nhân

Mỗi thành viên tự viết một mục bên dưới (chép mẫu, đổi tiêu đề thành họ tên không dấu và MSSV, ví dụ `## NguyenVanAn-20241234`).

## CaoTrungHieu-2A202603993

Email: 26ai.hieuct@vinuni.edu.vn

### Phần việc phụ trách

Cả hai phần (nhóm một người).
- Phần 1: [`submission/sqlenv/`](submission/sqlenv/) (`db.py`, `tasks.py`, `env.py`, `verifier.py`) và [`submission/red_team.py`](submission/red_team.py).
- Phần 2: [`submission/generate.py`](submission/generate.py), [`submission/build_dataset.py`](submission/build_dataset.py), [`submission/data/`](submission/data/) và [`submission/README.md`](submission/README.md).

### Đóng góp cụ thể

- **Task:** Text-to-SQL trên DB SQLite bán hàng sinh từ seed, gồm 19 template câu hỏi (12 cơ bản, 7 khó).
- **Verifier:** SQL chỉ được một lệnh, chỉ đọc (authorizer), có giới hạn bước và số dòng. Kết quả phải khớp SQL tham chiếu trên DB thấy được, cộng thêm 2 DB ẩn ngẫu nhiên và 2 DB ẩn "biên".
- **Thử lừa verifier:**
  - 19 exploit viết tay. Verifier ngây thơ cho lọt 7 (hardcode đáp án, trùng dòng, sai thứ tự…); verifier cuối chỉ cho qua 2 ca cố ý cho qua.
  - Mutation test 860 câu SQL sai. Số câu bị bắt tăng từ 621 lên 699 sau 2 bản vá: ép có giá trùng, và thêm DB biên.
  - Đọc các mẫu bị loại thì phát hiện verifier tự sai: đánh FAIL khi đáp án tham chiếu là NULL. Đã vá bằng cách chỉ chọn DB biên có đáp án xác định.
- **Dataset:** `gemini-3.5-flash-lite` chạy 76 task × 4 lượt = 304 lượt, được 294 PASS và 10 FAIL. Giữ 148 mẫu PASS sau khi khử trùng, 10 mẫu bị loại có kèm lý do, 10 cặp DPO.

### Bằng chứng

- Số dataset (304 / 294 / 10 / 148), tính lại không cần API key: `cd submission && python build_dataset.py data/runs_gemini-3.5-flash-lite.jsonl --outdir data/dataset`
- Số red-team: `python red_team.py`
- Log thô: [`submission/data/runs_gemini-3.5-flash-lite.jsonl`](submission/data/runs_gemini-3.5-flash-lite.jsonl)
- Chưa làm: so sánh với model thứ hai, train thử trên dataset.

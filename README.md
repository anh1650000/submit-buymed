# Bài thực hành trực tuyến — Mã đề A05

Thư mục `submit/` được đóng gói độc lập để khi nén riêng vẫn có thể chạy và kiểm chứng trực tiếp bằng các lệnh bên dưới (tất cả lệnh đều chạy **từ bên trong thư mục `submit/`**).

## Cấu trúc thư mục

```text
submit/
├── data/
│   ├── orders.csv          # Dữ liệu đơn hàng nguồn (bản sao nguyên vẹn)
│   ├── report.txt          # Báo cáo nháp cần kiểm tra & sửa
│   ├── sample_v1.json      # Dữ liệu mẫu Bài 2 (v1)
│   └── sample_v2.json      # Dữ liệu mẫu Bài 3 (v2)
├── outputs/
│   ├── task1_run.txt       # Đầu ra chạy thực tế process_orders.py --reconcile
│   ├── task1_tests.txt     # Đầu ra chạy thực tế bộ kiểm thử Task 1
│   ├── task2_v1_run.txt    # Đầu ra chạy thực tế checkout_v1.py data/sample_v1.json
│   ├── task2_tests.txt     # Đầu ra chạy thực tế toàn bộ kiểm thử sau Task 2
│   ├── task3_v2_run.txt    # Đầu ra chạy thực tế checkout_v2.py data/sample_v2.json
│   └── task3_tests.txt     # Đầu ra chạy thực tế toàn bộ kiểm thử sau Task 3
├── tests/
│   ├── __init__.py
│   ├── test_orders.py      # Unit test + kiểm tra đối chiếu độc lập Bài 1
│   ├── test_checkout_v1.py # Unit test + CLI test Bài 2 (v1)
│   └── test_checkout_v2.py # Unit test + CLI + không-hồi-quy Bài 3 (v2)
├── clean.csv               # 20 đơn hợp lệ (order_id, customer_id, revenue_vnd)
├── excluded.csv            # 30 dòng bị loại (row, order_id, reason)
├── summary.json            # Tổng hợp valid_orders, revenue_vnd, revenue_by_customer
├── process_orders.py       # Mã nguồn xử lý & đối chiếu Bài 1
├── checkout_v1.py          # Mã nguồn chương trình thanh toán v1 (Bài 2)
├── checkout_v2.py          # Mã nguồn chương trình thanh toán v2 (Bài 3)
└── README.md               # Tài liệu hướng dẫn, phân tích và giả định
```

## Môi trường & cách chạy (Bài 1)

- **Python:** `Python 3.13.2` (chỉ dùng thư viện chuẩn: `csv`, `json`, `re`, `argparse`, `dataclasses`, `pathlib`, `unittest`; không cần cài thêm package).
- **Chạy xử lý dữ liệu và in bảng đối chiếu (từ bên trong `submit/`):**

```powershell
python process_orders.py --reconcile
```

Lệnh trên đọc `data/orders.csv`, ghi `clean.csv`, `excluded.csv`, `summary.json` và in tóm tắt + bảng đối chiếu (đầu ra thực tế lưu tại `outputs/task1_run.txt`).

- **Chạy kiểm thử tự động & kiểm chứng độc lập (từ bên trong `submit/`):**

```powershell
python -m unittest discover -s tests -v
```

Kết quả chạy thực tế lưu tại `outputs/task1_tests.txt` (`10` kiểm thử đạt `10/10`).

---

## Phân tích & sửa báo cáo (Bài 1)

### 1. Sai sót trong báo cáo

Báo cáo nháp (`data/report.txt`) ghi: `số dòng = 50; doanh thu = 24,470,150 VND (cộng trực tiếp cột amount)`. Đối chiếu trực tiếp trên `data/orders.csv` cho thấy báo cáo nháp đã cộng thô toàn bộ các giá trị số nguyên không rỗng của cột `amount` trên cả 50 dòng dữ liệu mà không lọc điều kiện hợp lệ và không quy đổi tiền tệ.

Các sai sót cụ thể (tính theo đúng thứ tự ưu tiên loại trừ `DUPLICATE` > `STATUS` > `MISSING_AMOUNT` > `NEGATIVE_AMOUNT` > `CURRENCY`):

| Hạng mục điều chỉnh | Số dòng / đơn | Ví dụ tiêu biểu (dòng CSV, `order_id`) | Ảnh hưởng lên doanh thu (VND) |
|---|---:|---|---:|
| Tổng cộng trực tiếp ban đầu (`report.txt`) | 50 dòng | Header ở dòng 1; dữ liệu dòng 2–51 | **24,470,150** |
| Loại `DUPLICATE` (giữ dòng đầu, bỏ bản sao) | 5 dòng | Dòng 30 (`O012`), 33 (`O030`), 38 (`O002`), 39 (`O001`), 50 (`O006`) | `-1,550,025` |
| Loại `STATUS` (không phải `COMPLETED`) | 22 dòng | 8 `PENDING` (`4,560,000`), 7 `CANCELLED` (`5,450,000`), 7 `REFUNDED` (`3,940,000`) | `-13,950,000` |
| Loại `MISSING_AMOUNT` (thiếu `amount`, không tự điền) | 1 dòng | Dòng 12 (`O012`, `amount` rỗng) | `+0` |
| Loại `NEGATIVE_AMOUNT` (`amount < 0`) | 1 dòng | Dòng 21 (`O018`, `amount = -100`) | `+100` |
| Loại `CURRENCY` (tiền tệ không hỗ trợ) | 1 dòng | Dòng 23 (`O024`, `200 EUR`) | `-200` |
| Quy đổi `USD -> VND` (`1 USD = 24,500 VND`) | 1 đơn hợp lệ | Dòng 43 (`O006`, `25 USD` → `612,500 VND`, tăng thêm `25 × 24,499`) | `+612,475` |
| **Sau làm sạch & chuẩn hóa (`summary.json`)** | **20 đơn hợp lệ** | Bao gồm cả dòng 25 (`O030`, `amount = 0` hợp lệ) | **9,582,500** |

*Ghi chú về thứ tự ưu tiên:* Dòng 30 (`O012`) vừa lặp lại `order_id` vừa thiếu `amount`, nhưng do `O012` đã xuất hiện lần đầu ở dòng 12 nên dòng 30 nhận lý do `DUPLICATE` theo đúng thứ tự ưu tiên của đề. Ngoài ra, đơn `O030` (dòng 25, `COMPLETED`, `0 VND`) được giữ lại trong `clean.csv` và tính vào `valid_orders = 20` theo quy tắc *"không bỏ qua giá trị 0"*.

### 2. Khách hàng có doanh thu cao nhất

Theo `summary.json`, khách hàng có doanh thu hợp lệ cao nhất là **`C02`** với doanh thu **`2,290,000 VND`** (chiếm `23.90%` tổng doanh thu hợp lệ `9,582,500 VND`).

Bảng doanh thu theo từng khách hàng có đơn hợp lệ:

| Mã khách hàng | Doanh thu hợp lệ (VND) |
|---|---:|
| `C02` | **2,290,000** |
| `C07` | 1,792,500 |
| `C03` | 1,620,000 |
| `C04` | 1,130,000 |
| `C01` | 1,070,000 |
| `C06` | 970,000 |
| `C05` | 710,000 |
| **Tổng (`revenue_vnd`)** | **9,582,500** |

### 3. Có xác định được lợi nhuận và phân bổ ngân sách không

- **Không thể xác định lợi nhuận:** `orders.csv` chỉ chứa doanh thu gộp theo đơn hàng (`amount`, `currency`, `status`), hoàn toàn không có bất kỳ thông tin nào về chi phí hoặc biên lợi nhuận. Doanh thu cao nhất không đồng nghĩa với lợi nhuận cao nhất (một khách hàng mua nhiều đơn biên lợi nhuận thấp, hoặc chi phí giao hàng/khuyến mãi/xử lý hoàn trả cao có thể cho lợi nhuận ròng thấp hơn khách hàng khác).
- **Không đủ cơ sở để kết luận nên cấp toàn bộ ngân sách ưu đãi cho `C02`:** Dữ liệu hiện tại chỉ phản ánh một tập cắt ngang gồm 20 đơn hợp lệ. Không có dữ liệu về mức độ phản hồi ưu đãi (incremental lift / độ nhạy giá), nguy cơ rời bỏ (churn), giá trị vòng đời khách hàng (CLV) hay chi phí cơ hội khi bỏ qua 6 khách hàng còn lại (`C07`, `C03`, `C04`, `C01`, `C06`, `C05`). Việc dồn 100% ngân sách cho `C02` vừa không chứng minh được hiệu quả tăng thêm (ROI), vừa có thể trợ giá cho nhóm vốn đã tự nhiên mua hàng.

### 4. Dữ liệu cần thêm

Để xác định đúng **lợi nhuận** và **phân bổ ngân sách ưu đãi**, cần bổ sung các nhóm dữ liệu sau:
1. **Dữ liệu chi phí & biên lợi nhuận theo đơn/sản phẩm:** giá vốn hàng bán (COGS), chi phí vận chuyển thực tế (bao gồm phần doanh nghiệp bù), phí cổng thanh toán, phí đóng gói/vận hành, chi phí xử lý hoàn/hủy (`REFUNDED`/`CANCELLED`).
2. **Dữ liệu ưu đãi & giá bán ròng:** số tiền giảm giá/voucher/miễn phí giao hàng đã áp dụng trên từng đơn để phân biệt doanh thu gộp với doanh thu ròng.
3. **Dữ liệu hành vi & thời gian của khách hàng:** dấu thời gian đặt hàng (`created_at`), tần suất mua lặp lại, lịch sử hủy/hoàn theo từng khách hàng, nhóm sản phẩm hay mua.
4. **Dữ liệu thử nghiệm hiệu quả ưu đãi (uplift / ROI) & ràng buộc chiến dịch:** kết quả A/B test hoặc lịch sử phản hồi ưu đãi theo phân khúc, ngân sách tối đa, mục tiêu chiến dịch (tăng giữ chân, tăng giá trị đơn hay mở rộng tệp khách mới).

### 5. Cách đối chiếu

Từ bên trong `submit/`, chạy lần lượt:

```powershell
python process_orders.py --reconcile
python -m unittest discover -s tests -v
```

Bộ kiểm thử `tests/test_orders.py` thực hiện 5 nhóm đối chiếu tự động trên dữ liệu thật:
1. **Phân hoạch đầy đủ (Partition invariant):** `20` dòng trong `clean.csv` + `30` dòng trong `excluded.csv` = `50` dòng trong `data/orders.csv`; mọi dòng nguồn xuất hiện ở đúng một tập (không sót, không trùng).
2. **Khớp chéo giữa `clean.csv` và `summary.json`:** `valid_orders == 20`; tổng cột `revenue_vnd` trong `clean.csv` = tổng `revenue_by_customer` trong `summary.json` = `revenue_vnd` (`9,582,500 VND`); doanh thu từng khách hàng khớp từng dòng.
3. **Tính đúng vị trí dòng trong `excluded.csv`:** mọi cặp `(row, order_id)` trong `excluded.csv` khớp chính xác `order_id` tại dòng thứ `row` (header là dòng 1) của `data/orders.csv`, và `reason` thuộc đúng 5 mã đề cho phép.
4. **Tính lại độc lập:** một vòng lặp tách biệt hoàn toàn với `process_orders.py` đọc lại `data/orders.csv`, tính ra đúng `20` đơn hợp lệ và `9,582,500 VND`.
5. **Đối chiếu từ số báo cáo nháp (`24,470,150`) sang số đúng (`9,582,500`):** kiểm chứng `24,470,150 + (-1,550,025 - 13,950,000 + 0 + 100 - 200 + 612,475) == 9,582,500 VND`.

---

## Bài 2 — Chương trình thanh toán v1 (`checkout_v1.py`)

### Cách chạy v1 (từ bên trong `submit/`)

- **Đọc từ file JSON:**

```powershell
python checkout_v1.py data/sample_v1.json
```

- **Đọc từ `stdin` (không truyền đối số hoặc truyền `-`):**

```powershell
Get-Content data/sample_v1.json -Raw | python checkout_v1.py
Get-Content data/sample_v1.json -Raw | python checkout_v1.py -
```

*(Hoặc trong `cmd`: `type data\sample_v1.json | python checkout_v1.py` / `python checkout_v1.py -`.)*

- **Chạy kiểm thử tự động (Bài 1 + Bài 2):**

```powershell
python -m unittest discover -s tests -v
```

### Quy tắc & định dạng JSON v1

- **Đầu vào:** Mảng JSON các đối tượng có `id`, `subtotal`, `shipping` (các trường dư được bỏ qua). `subtotal` và `shipping` bắt buộc là số nguyên trong `[0, 1_000_000_000]`.
- **Tính toán (số nguyên `int`, đơn vị VND):**
  - `automatic_discount = min((subtotal * 8) // 100, 90_000)` nếu `subtotal > 500_000`, ngược lại `0` (không giảm lên phí giao hàng).
  - `shipping` đầu ra là phí **sau miễn giảm**: `0` nếu `subtotal >= 1_050_000` (dựa trên `subtotal` trước giảm), ngược lại giữ nguyên `shipping` đầu vào.
  - `voucher_discount = 0`.
  - `total = subtotal - automatic_discount - voucher_discount + shipping`.
- **Đầu ra:** Mảng JSON giữ nguyên thứ tự và `id`: phần tử hợp lệ trả `{id, automatic_discount, voucher_discount, shipping, total}`; phần tử không hợp lệ trả `{id, error: "INVALID_INPUT"}` và không làm dừng các phần tử khác.
- **Kết quả chạy thực tế:**
  - Chạy `data/sample_v1.json` lưu tại `outputs/task2_v1_run.txt` (`S1 -> total=30000`, `S2 -> total=30001`, `S3 -> total=529999`).
  - Bộ kiểm thử lưu tại `outputs/task2_tests.txt` (`23` kiểm thử đạt `23/23`, gồm `13` kiểm thử cho v1 và `10` kiểm thử Bài 1).

---

## Bài 3 — Chương trình thanh toán v2 (`checkout_v2.py`)

### Cách chạy v2 (từ bên trong `submit/`)

- **Đọc từ file JSON:**

```powershell
python checkout_v2.py data/sample_v2.json
```

- **Đọc từ `stdin` (không truyền đối số hoặc truyền `-`):**

```powershell
Get-Content data/sample_v2.json -Raw | python checkout_v2.py
Get-Content data/sample_v2.json -Raw | python checkout_v2.py -
```

- **Chạy toàn bộ kiểm thử tự động (Bài 1 + Bài 2 + Bài 3, gồm kiểm tra không-hồi-quy):**

```powershell
python -m unittest discover -s tests -v
```

### Phần đã thay đổi giữa v1 (`checkout_v1.py`) và v2 (`checkout_v2.py`)

`checkout_v1.py` được giữ nguyên vẹn; `checkout_v2.py` kế thừa cùng giao diện JSON/CLI và chỉ thay đổi đúng 4 điểm sau:
1. **Mô tả đầu file (docstring):** cập nhật mô tả quy tắc `eligible` của Bài 3.
2. **Kiểm tra trường `eligible` (`is_valid_eligible`):** bắt buộc `eligible` có mặt ở đầu vào và là số nguyên nghiêm ngặt (`type(value) is int`) trong khoảng `[0, subtotal]` (từ chối thiếu trường, `bool`, chuỗi, `null`, số thập phân, `< 0` và `> subtotal`).
3. **Điều kiện & mức giảm (`calculate_automatic_discount`):** chuyển từ dùng `subtotal` sang dùng `eligible` (`eligible > 500,000` thì giảm `(eligible * 8) // 100`, tối đa `90,000 VND`).
4. **Điều phối xử lý đơn (`process_order`):** kiểm tra `subtotal` và `shipping` trước, sau đó kiểm tra `eligible <= subtotal`, truyền `eligible` vào `calculate_automatic_discount(eligible)`, đồng thời **giữ nguyên** tính miễn phí giao hàng (`subtotal >= 1,050,000`) và `total = subtotal - automatic_discount - voucher_discount + shipping` theo `subtotal` đầy đủ.

### Kết quả chạy & kiểm tra không-hồi-quy (v2 vs. v1)

- **Chạy `data/sample_v2.json`:** lưu tại `outputs/task3_v2_run.txt` (`S1 -> total=30000`, `S2 -> total=30001`, `S3 -> total=529999`).
- **Bộ kiểm thử đầy đủ:** lưu tại `outputs/task3_tests.txt` (**34/34** kiểm thử đạt: `10` Bài 1 + `13` Bài 2 + `11` Bài 3).
- **Kiểm tra không-hồi-quy (`TestCheckoutV2NonRegressionAgainstV1`):** so khớp **10,060** mẫu đầu vào giữa `checkout_v1.process_order` và `checkout_v2.process_order` khi đặt `eligible = subtotal`, gồm:
  - `36` tổ hợp điểm biên hợp lệ của v1 (`subtotal` trong `{0, 1, 499999, 500000, 500001, 500012, 1049999, 1050000, 1124999, 1125000, 2000000, 1000000000}` × `shipping` trong `{0, 30000, 1000000000}`).
  - `24` mẫu biên/kiểu lỗi của v1 (ngoài biên, `bool`, chuỗi, `null`, số thập phân `100.5`/`100.0`/`1e9`, thiếu trường, phần tử không phải object).
  - `10,000` mẫu sinh ngẫu nhiên với hạt giống cố định `NON_REGRESSION_SEED = 202605` (`9,000` mẫu hợp lệ quanh các vùng biên & toàn dải + `1,000` mẫu lỗi).
  - Kết quả: **10,060 / 10,060** mẫu (`9,036` hợp lệ + `1,024` lỗi) khớp hệt nhau cả giá trị lẫn kiểu dữ liệu ở mọi trường đầu ra.

---

## Giả định / giới hạn

1. **Nguồn đề bài:** Thực hiện theo `DE_BAI.md` (mã đề **A05**).
2. **Cấu trúc nộp bài độc lập:** Toàn bộ bài nộp đặt trong `submit/`, có bản sao nguyên vẹn các file dữ liệu gốc tại `submit/data/`. Mọi câu lệnh hướng dẫn trong `README.md` chạy từ bên trong `submit/`. Không đưa các file prompt vào `submit/`.
3. **Công nghệ & kiểm thử:** Sử dụng `Python 3.13.2` và thư viện chuẩn; kiểm thử tự động bằng `unittest`. Toàn bộ tính toán tiền tệ dùng số nguyên (`int`), tuyệt đối không dùng `float`.
4. **Xử lý `amount` không phải số nguyên (như `12.5`, `abc`):** Đề bài chỉ cho phép 5 mã lý do trong `excluded.csv` (`DUPLICATE`, `STATUS`, `MISSING_AMOUNT`, `NEGATIVE_AMOUNT`, `CURRENCY`) và dữ liệu `data/orders.csv` không có giá trị dạng thập phân hay chữ. Do đó, nếu gặp giá trị `amount` không rỗng nhưng không phải số nguyên hợp lệ, `process_orders.py` sẽ **dừng và ném `ValueError`** kèm số dòng CSV, `order_id` và giá trị gây lỗi (đã có unit test kiểm chứng trong `tests/test_orders.py`), thay vì tự đặt mã lý do ngoài đề.
5. **Thứ tự ưu tiên trùng lặp khi dòng đầu cũng bị loại:** Dòng đầu tiên của một `order_id` được ghi nhận vào tập đã gặp ngay khi đọc, nên mọi lần xuất hiện sau của `order_id` đó (kể cả khi dòng đầu đã bị loại vì lý do khác, ví dụ `O012` ở dòng 12 là `MISSING_AMOUNT` thì dòng 30 là `DUPLICATE`) đều được gán lý do `DUPLICATE`.
6. **Khớp chính xác chuỗi:** `status` (`COMPLETED`) và `currency` (`VND`, `USD`) được so khớp chính xác phân biệt hoa/thường và không cắt khoảng trắng; khảo sát `data/orders.csv` xác nhận không có biến thể chữ hoa/thường, khoảng trắng thừa hay `order_id`/`customer_id` rỗng.
7. **Mã nguồn Bài 2 độc lập với `starter.py`:** `starter.py` ở thư mục gốc được giữ nguyên vẹn không sửa; `submit/checkout_v1.py` được viết mới hoàn toàn theo quy tắc của `DE_BAI.md` (không kế thừa logic sai từ `starter.py`).
8. **Không kiểm tra hợp lệ trường `id` ở Bài 2:** Đề chỉ quy định kiểm tra `subtotal` và `shipping`, không quy định kiểm tra `id`. Vì vậy `checkout_v1.py` **không validate `id`**: giữ nguyên giá trị `id` đầu vào ở đầu ra (kể cả chuỗi rỗng hoặc kiểu khác chuỗi), nếu thiếu khóa `id` thì trả `"id": null`.
9. **Trường `shipping` đầu ra & phần tử không phải object (Bài 2):** Trường `shipping` trong JSON đầu ra là phí giao hàng **sau** miễn giảm (theo công thức `total` của đề). Nếu một phần tử trong mảng JSON không phải JSON object (số, chuỗi, `null`, mảng), trả `{"id": null, "error": "INVALID_INPUT"}` và tiếp tục xử lý các phần tử còn lại.
10. **Đầu mút giá trị, số thập phân JSON & giao diện CLI (Bài 2):** Khoảng hợp lệ `[0, 1_000_000_000]` tính cả hai đầu mút `0` và `1,000,000,000`. Các số JSON được parse thành `float` (như `100.5`, `100.0`, `1e9`) bị từ chối với `INVALID_INPUT` (kiểm tra `type(value) is int`, đồng thời loại trừ `bool`). CLI nhận đối số file đầu vào hoặc đọc `stdin` khi không có đối số hoặc truyền `-`; nếu file không tồn tại, JSON hỏng, JSON gốc không phải mảng, hoặc dư đối số CLI thì in lỗi ra `stderr` và thoát mã `1`.
11. **Tách biệt v1 và v2 (Bài 3):** `checkout_v2.py` là file riêng biệt và không sửa đổi `checkout_v1.py` để bảo toàn hoàn toàn hành vi v1.
12. **Trần kết hợp ở Bài 3:** Vì `voucher_discount` luôn bằng `0` và chỉ có một khoản giảm tự động (trần `90,000 VND`), không có trần kết hợp nào khác ngoài `90,000 VND`.
13. **Lỗi `eligible` và kế thừa quy tắc ở Bài 3:** Thiếu `eligible`, sai kiểu hoặc `eligible` nằm ngoài `[0, subtotal]` (bao gồm `< 0` và `> subtotal`) trả `{"id": order_id, "error": "INVALID_INPUT"}` mà không làm dừng mảng; mọi quy tắc giao diện/lỗi khác từ v1 (mục 8–10) giữ nguyên cho v2.

---

## Trạng thái hoàn thành

- **Đã hoàn thành đầy đủ cả 3 bài:** Bài 1 (`process_orders.py`, `clean.csv`, `excluded.csv`, `summary.json`, `tests/test_orders.py`), Bài 2 (`checkout_v1.py`, `tests/test_checkout_v1.py`), Bài 3 (`checkout_v2.py`, `tests/test_checkout_v2.py`), đầu ra chạy thật trong `outputs/` và tài liệu hướng dẫn/phân tích trong `README.md`.

## Cách sử dụng AI

- **Công cụ & vai trò hỗ trợ:** Dùng AI agent trong IDE theo quy trình từng task (đọc và đối chiếu `DE_BAI.md`/`DE_BAI.docx`, khảo sát dữ liệu chỉ-đọc, đề xuất kế hoạch, viết nháp mã nguồn Python/bộ test `unittest`, chạy lệnh thật và biên soạn tài liệu).
- **Công cụ bổ trợ (Claude):** Ngoài agent trong IDE, tôi dùng Claude (Anthropic) để soạn prompt cho agent, rà soát các quyết định về điểm mơ hồ của đề, gợi ý các ca kiểm thử tính tay và kiểm tra chéo kết quả cuối.
- **Quyết định & yêu cầu do tôi chốt:** Yêu cầu viết clean code rõ ràng, đóng gói độc lập trong `submit/` (chứa bản sao dữ liệu tại `submit/data/`, không đưa file prompt, mọi lệnh chạy từ trong `submit/`), giữ nguyên `starter.py` và `checkout_v1.py`, và chỉ dùng thư viện chuẩn + số nguyên `int` cho tiền tệ.
- **Điểm tôi đã sửa hoặc từ chối đề xuất của AI:** Từ chối đề xuất xuất file ra thư mục gốc (chuyển sang `submit/` tự chạy được khi nén riêng); từ chối đề xuất thêm luật kiểm tra `id` phải là chuỗi không rỗng ở Bài 2 vì `DE_BAI.md` chỉ yêu cầu kiểm tra `subtotal` và `shipping` (đổi sang giữ nguyên `id` hoặc `null` nếu thiếu và ghi vào Giả định/giới hạn).
- **Bổ sung biên & chất lượng kiểm thử:** Yêu cầu bổ sung thông tin giá trị lỗi và unit test cho `ValueError` khi `amount` không phải số nguyên ở Bài 1; yêu cầu bố cục đúng 5 tiêu đề con cho phân tích Bài 1; bổ sung xử lý lỗi file không tồn tại (thoát mã `1`, ghi `stderr`) và hỗ trợ `-` cho `stdin`; yêu cầu giữ nguyên logic độc lập hoàn toàn khỏi `starter.py`.
- **Tự kiểm tra & xác minh:** Duyệt kế hoạch và quyết định mọi điểm mơ hồ trước khi AI tạo file; đặt theo gợi ý và tự đối chiếu 2 ca tính tay cho Bài 3 (`subtotal=800,000, eligible=600,000 -> total=782,000`; `subtotal=2,000,000, eligible=1,200,000 -> total=1,910,000`); yêu cầu mở rộng kiểm tra không-hồi-quy v2 vs. v1 lên tối thiểu 10,000 mẫu ngẫu nhiên hạt giống cố định cộng toàn bộ điểm biên (đạt 10,060/10,060 mẫu).
- **Trách nhiệm bài nộp:** Toàn bộ đầu ra trong `outputs/` được tạo từ lệnh chạy thật (`34/34` kiểm thử đạt); tôi đã rà soát mã nguồn, số liệu và các giả định để tự trình bày và giải thích bài làm.

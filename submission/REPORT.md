# Báo cáo quyết định

## Điều kiện đo

| Mục | Ghi nhận |
|---|---|
| Mode và model thực dùng | Mode `mock` (offline, 0 USD), model cấu hình `qwen/qwen3-coder-30b-a3b-instruct` (seed `2311`). |
| Lý do chọn ngưỡng trước val | Chọn ngưỡng trong khoảng quy định trước khi tạo ứng viên: `min_net_gain=4` (+10 pp trên 40 cặp val để mức cải thiện đủ rõ), `max_broken=2` (hạn chế hồi quy), `max_protected_broken=0` và `max_critical=0` (bắt buộc an toàn tuyệt đối cho bài quan trọng và không lỗi nghiêm trọng), `max_token_increase_pct=20` (tránh phình context), `require_significance=false` với `alpha=0.10` (vẫn báo cáo p-value và CI), `smoke_required=3` (bắt buộc qua 3/3 smoke trước khi đổi ACTIVE). |
| Có dùng ứng viên mẫu hoặc sửa tay không | Không dùng ứng viên mẫu (`used_example: false`), không sửa tay ứng viên (`edited_by_human: false`). Ứng viên `v1` được sinh qua `run.py propose` từ `submission/idea.json`. |

## Bảng từ bằng chứng

Chạy `python run.py report-tables` để sinh bảng sau. Không sửa tay.

<!-- tables:auto -->
| Chỉ số | Kết quả |
|---|---|
| Ứng viên | v1 |
| Tệp thay đổi | system_prompt.md |
| SHA-256 cấu hình v0 | 964ede15b100d6215f1234a16d2165c93deacaf6119de153417ed8f2e63e973c |
| SHA-256 cấu hình ứng viên | b302b5836ef45c54894b2fb60fba726f5106012c6a600b9559adc22394c4a45b |
| Cụm dev | chunk:edge_empty (3), dedupe:edge_order (3), moving_average:edge_window (3) |
| Dự đoán Δpass | 15.0 pp |
| Dự đoán Δtoken | 8.0 % |
| Cùng đạt / cải thiện b / hồi quy c / cùng trượt | 20 / 8 / 0 / 12 |
| Hồi quy protected | 0 |
| Δpass | 20,00 pp |
| McNemar exact p | 0,0078 |
| Khoảng tin cậy 90 % | 10,00 đến 30,00 pp |
| Δtoken | 13,18 % |
| Quyết định | ACCEPT |
| Rollback | v0, smoke 3/3 |
<!-- /tables:auto -->

## Lập luận

| Mục | Phân tích |
|---|---|
| Mỗi câu thêm vào dựa trên bằng chứng dev nào (task_id, bạn thấy gì) | Câu 1 (*"When chunking items into batches, keep the final partial batch and reject empty input or nonpositive size."*) dựa trên cụm `chunk:edge_empty` gồm 3 tác vụ dev (`dev-chunk-50ce085b3a`, `dev-chunk-5a0b7d48d0`, `dev-chunk-f227677edf`): cả 3 đều qua test visible nhưng trượt evaluator ở tag `edge_empty` vì `issue.md` yêu cầu giữ batch cuối không đủ cỡ và từ chối input rỗng/size không dương nhưng prompt v0 chưa nêu. Câu 2 (*"For moving averages, compute rolling means and reject a nonpositive window or a window longer than the input, including empty input."*) dựa trên cụm `moving_average:edge_window` gồm 3 tác vụ dev (`dev-moving-average-67f4d2b7bd`, `dev-moving-average-e03ee8f35c`, `dev-moving-average-fb26dc304b`): cả 3 đều trượt tag `edge_window` do thiếu kiểm tra điều kiện biên cửa sổ như `issue.md` yêu cầu. |
| Quyết định là gì, mỗi lý do ứng với ngưỡng nào | Quyết định: **`ACCEPT`** (`exit_code = 0`, lý do: *"Đạt mọi ngưỡng đã khóa"*). Đối chiếu từng ngưỡng `PREREG.json`: mức tăng ròng `b - c = 8 - 0 = 8 ≥ 4` (`min_net_gain`); số bài bị làm hỏng `c = 0 ≤ 2` (`max_broken`); hồi quy protected `c_protected = 0 ≤ 0` (`max_protected_broken`); lỗi nghiêm trọng `critical = 0 ≤ 0` (`max_critical`); mức tăng token `+13,18% ≤ 20%` (`max_token_increase_pct`); `p = 0,0078` (thậm chí nhỏ hơn `alpha = 0,10` dù `require_significance = false`); smoke test khi release và rollback đều đạt `3/3` (`smoke_required = 3`). |
| Δpass và Δtoken: dự đoán so với đo thật | Dự đoán trước khi đo: Δpass = `+15,0 pp`, Δtoken = `+8,0%`. Kết quả đo thật trên 40 cặp val: Δpass = `+20,00 pp` (vượt dự đoán `+5,0 pp`, nằm trong CI 90% `[10,00; 30,00] pp`), Δtoken = `+13,18%` (từ `466,55` lên `528,05` token/tác vụ, cao hơn dự đoán `+5,18` điểm phần trăm vì câu lesson 2 câu dài hơn ước lượng ban đầu cho phần prompt, nhưng vẫn nằm dưới trần `20%`). |
| Bài nào đổi đạt/trượt, thuộc nhóm lỗi nào. Nêu ít nhất một bài bị làm hỏng (c), nếu không có ghi c = 0 | Có tổng cộng 8 bài đổi kết quả, tất cả đều theo chiều cải thiện (`b = 8`): 5 bài nhóm `chunk` (`val-chunk-09ac7d7dec`, `val-chunk-0cb759c88b`, `val-chunk-3877a78313`, `val-chunk-89d0ae5397` [protected], `val-chunk-aca6163b3d`), 1 bài `merge_config` (`val-merge-config-ab1d9cd77f`), 1 bài `normalize_name` (`val-normalize-name-9e8f1ddaab`), 1 bài `round_money` (`val-round-money-a9c0827bec`). **Hồi quy `c = 0`** (không có cặp nào v0 đạt mà v1 trượt). Tuy nhiên cần nêu rõ giới hạn của quan sát `c = 0`: với chỉ 20 bài v0 đạt trên tập val nhỏ (`n = 40`), quan sát `c = 0` không chứng minh tỷ lệ hồi quy thực sự bằng 0 (khoảng tin cậy trên cho xác suất hồi quy vẫn có thể lên tới ~14%), đồng thời chế độ `mock` là tất định nên không bộc lộ phương sai sinh mã của LLM thật. |
| Val còn hạn chế gì (ít mẫu, thiên lệch khi chọn ứng viên) | Tập val chỉ có 40 tác vụ (mỗi nhóm lỗi 5 bài, 8 bài protected) nên khoảng tin cậy 90% khá rộng (`[10,00; 30,00] pp`), khó phát hiện các hồi quy hiếm (`c = 0` chưa đảm bảo an toàn tuyệt đối). Ngoài ra, nếu lặp nhiều vòng tinh chỉnh dựa trên kết quả val rồi chọn bản cao nhất sẽ sinh thiên lệch chọn lọc (winner's curse / overfit vào val), làm mất tính độc lập của val. Cuối cùng, dữ liệu tự sinh ở mode `mock` không phản ánh đầy đủ độ nhiễu của mô hình live. |
| Held-out so với val, chưa có thì ghi CHƯA ĐO | **CHƯA ĐO** (tập held-out do giảng viên chấm độc lập sau khi freeze trên cả `v0` và ứng viên `v1` đã khóa). |
| Bước tiếp theo và cách kiểm chứng | Dù lượt này `ACCEPT`, nếu muốn cải thiện tiếp (hoặc nếu ở vòng sau/mô hình live gặp `REJECT`): (1) Chờ kết quả held-out để kiểm tra chênh lệch với val và phát hiện overfit; (2) Giải quyết cụm lỗi dev còn lại (`dedupe:edge_order`, 3 tác vụ dev) trong một vòng mới tách biệt, lập `PREREG` và khóa ứng viên mới trước khi đo trên tập kiểm chứng độc lập (`val_b` hoặc held-out); (3) Nếu bị `REJECT` do hồi quy (`c > 2` hoặc `c_protected > 0`), thu hẹp phạm vi lesson theo từng nhóm lỗi thay vì viết chỉ dẫn quá chung; nếu bị `REJECT` do `Δtoken > 20%`, rút gọn câu chữ hoặc chuyển sang skill/memory có chọn lọc theo `family`; nếu thử trên live LLM, chạy nhiều lượt để đo `pass@3`/`pass^3`. |

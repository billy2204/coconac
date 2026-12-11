# CoCo — gói bàn giao cho agent

Bắt đầu tại [docs/agent-review/START_HERE.md](docs/agent-review/START_HERE.md).

Tài liệu yêu cầu hiện tại: [proposal](docs/agent-review/PROPOSAL.md), [plan](docs/agent-review/PLAN.md), [prompt review](docs/agent-review/AGENT_REVIEW_PROMPT.md), [trạng thái có cấu trúc](docs/agent-review/STATUS.json).

Model triển khai hiện tại là **full float32 nén lossless**, đã kiểm chứng bằng fixture trên ESP32-S3; chưa có micro thật. README gốc và các báo cáo cũ chứa lịch sử int8. Ưu tiên tài liệu bàn giao và `reports/esp32s3_float/` khi xác định hiện trạng.

Giải nén cả hai archive vào cùng thư mục để có source, web snapshot, dữ liệu WAV và model Keras cho tái lập. Manifest hai gói có tên riêng để không ghi đè khi giải nén chung.

> 🌐 **Language:** [English](README.md) | **Tiếng Việt**

# Pathway v0.35.0 Real-Time Streaming RAG Example (`pathway-rag-example`)

> **Dự án #5 / 9 trong lộ trình học thực chiến RAG (mỗi thư viện một repo độc lập):**
> Làm chủ mô hình **Real-Time Streaming & Live Incremental RAG** với **Pathway v0.35.0** — khác với batch RAG bị cũ dữ liệu cho tới khi bạn chạy lại lệnh `ingest`, Pathway liên tục theo dõi nguồn tài liệu và cập nhật tăng dần chỉ mục Rust differential dataflow chỉ trong vài mili-giây mỗi khi file được **tạo mới, chỉnh sửa hoặc xóa**. Chạy native trực tiếp trên Mac Apple Silicon (`pathway==0.35.0` arm64) hoặc 1 container Docker, kèm sẵn **demo live-sync offline (`make demo-offline`)**.

```text
data/live_docs/*.md  (Theo dõi liên tục — TẠO MỚI / SỬA / XÓA)
   │
   ▼  pw.io.fs.read(..., mode="streaming", with_metadata=True)
┌─────────────────────────────────────────────────────────────────────────┐
│ Pathway Differential Dataflow Live Index (In-Memory + Disk UDF Cache)   │
│  • POST /v1/statistics      -> file_count, last_modified, last_indexed  │
│  • POST /v2/list_documents  -> danh sách metadata tài liệu đang index   │
│  • POST /v1/retrieve        -> truy xuất top-K + lọc filepath_glob      │
│  • POST /v2/answer          -> trả lời RAG trực tiếp + context_docs     │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 1. Năm kiến thức Streaming RAG cốt lõi bạn sẽ nắm vững

1. **Incremental Indexing không gián đoạn (Zero-Downtime):** Thả file mới vào thư mục đang theo dõi và truy vấn ngay lập tức — không phải restart server hay embed lại tài liệu cũ.
2. **Cập nhật & Gỡ bỏ trực tiếp (Live Eviction):** Sửa trạng thái sự cố (`INVESTIGATING` → `RESOLVED`) hoặc xóa chính sách hết hạn — chunk cũ tự biến mất khỏi index để LLM không trích dẫn thông tin lỗi thời.
3. **Giám sát độ tươi dữ liệu (`/v1/statistics` & `/v2/list_documents`):** Kiểm tra `file_count`, `last_modified`, `last_indexed` và danh sách file đang index theo thời gian thực.
4. **Lọc truy xuất động theo Glob (`/v1/retrieve`):** Giới hạn phạm vi tìm kiếm với `filepath_globpattern` (ví dụ `*compliance*`) mà không cần tách nhiều collection vector.
5. **Chạy Native trên Apple Silicon & Docker:** Chạy `pathway==0.35.0` trực tiếp trên macOS arm64 (`make setup-live && make serve-live`) hoặc Docker (`make up`), kết nối Ollama local hoặc OpenAI.

---

## 2. Trải nghiệm Live Incremental Indexing trong 5 giây (Offline — không cần cài nặng)

```bash
# 1. Cài .venv cực nhẹ (chỉ httpx + python-dotenv)
make setup

# 2. Quan sát luồng TẠO MỚI -> SỬA -> LỌC GLOB -> XÓA đồng bộ live theo thời gian thực!
make demo-offline
```

`make demo-offline` sao chép `data/live_docs/` sang thư mục theo dõi tạm thời, mở mock server Pathway trên `127.0.0.1`, thả file mới `flash_outage.md` (`FLASH-999`), sửa trạng thái `INVESTIGATING` → `RESOLVED`, lọc `*compliance*`, rồi xóa file để chứng minh `FLASH-999` được gỡ sạch khỏi index.

---

## 3. Chạy Pathway v0.35.0 Live Server thật

### Cách A: Chạy Native trên macOS Apple Silicon / Linux *(nhanh nhất, không cần Docker)*
```bash
cp .env.example .env
make setup-live          # cài wheel native pathway[xpack-llm]==0.35.0
ollama serve             # bật Ollama với qwen2.5:3b & nomic-embed-text
make serve-live          # mở Pathway v0.35.0 tại http://127.0.0.1:8000
```

### Cách B: 1 Container Docker Compose (`127.0.0.1:8000`)
*(Khi dùng `PATHWAY_PROVIDER=ollama` mặc định, hãy bật `ollama serve` trên máy chủ trước để container kết nối qua `host.docker.internal:11434`. Container dùng `DOCKER_OLLAMA_BASE_URL`; `OLLAMA_BASE_URL` dành cho cách chạy native. Trên Linux, Ollama chỉ lắng nghe ở `127.0.0.1`, nên cần chạy Ollama với `OLLAMA_HOST` là địa chỉ Docker bridge, thường là `172.17.0.1`.)*
```bash
cp .env.example .env
make up
```

### Dùng OpenAI thay cho Ollama
Đặt `PATHWAY_PROVIDER=openai` và `OPENAI_API_KEY` trong `.env`. Để trống `PATHWAY_CHAT_MODEL` và `PATHWAY_EMBED_MODEL` để dùng `gpt-4o-mini` và `text-embedding-3-small`.

### Năm bài thực hành CLI với Live Server (ở terminal thứ 2)
```bash
# Bài 1: Kiểm tra chỉ số live & danh sách tài liệu đang index
make stats
make inputs

# Bài 2: Truy xuất từ nguồn dữ liệu Meridian Cloud
.venv/bin/python -m pathway_rag retrieve "INC-701 egress spike" --k 3

# Bài 3: Lọc truy xuất theo filepath_globpattern
.venv/bin/python -m pathway_rag retrieve "SOC2-LIVE" --glob "*compliance*" --k 2

# Bài 4: Hỏi đáp RAG trực tiếp qua /v2/answer
.venv/bin/python -m pathway_rag ask "What is the ALERT-FIN-01 budget threshold?"

# Bài 5: Thả file mới vào data/live_docs/ khi server đang chạy và truy vấn ngay lập tức!
printf '# Live Flash\nFLASH-888 status ACTIVE.\n' > data/live_docs/test_flash.md
sleep 1
.venv/bin/python -m pathway_rag retrieve "FLASH-888" --k 2
rm data/live_docs/test_flash.md
```

---

## 4. Kiểm thử & Bảo mật

```bash
make test
```

* `Dockerfile` chạy bằng user không phải root (`USER pathway`), ghim `python:3.12-slim` + `pathway==0.35.0`; `docker-compose.yml` chỉ bind **`127.0.0.1:8000:8000`**.
* Server thật và mock server offline dùng chung một bước kiểm tra file (`src/pathway_rag/files.py`): chỉ index file `.md` nằm trong thư mục theo dõi. File ẩn bị bỏ qua; symlink vòng lặp hoặc trỏ ra ngoài cũng bị bỏ qua kèm cảnh báo. Ở server thật, Pathway vẫn đọc các file đó trước, rồi bước kiểm tra loại chúng trước khi embed hay index.
* `make setup` cài dependency ghim hash từ `requirements.lock` (cập nhật bằng `make lock`). `make setup-live` ghim `pathway==0.35.0` nhưng không ghim các dependency gián tiếp.
* Không có secret trong các file được commit; `PathwayAPIError` che Bearer token (`[REDACTED]`).

---

## 5. Tham chiếu chính thức & Điều hướng chuỗi dự án

* **Mã nguồn chính thức Pathway:** [pathwaycom/pathway](https://github.com/pathwaycom/pathway)
* **Mẫu LLM App chính thức:** [pathwaycom/llm-app](https://github.com/pathwaycom/llm-app)
* **Dự án trước (#4/9):** [anythingllm-rag-example](https://github.com/AJackTi/anythingllm-rag-example) · **Tiếp theo (#6/9):** [privategpt-rag-example](https://github.com/AJackTi/privategpt-rag-example)

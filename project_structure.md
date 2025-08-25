# 📚 Moroccan Learning Chatbot Project — Résumé & Steps

## 🎯 Project Goal

Build a **chatbot integrated into a Moroccan learning site** that can answer students’ questions about courses, exercises, and exams. The system ingests educational PDFs from various sources, processes them into structured data, and powers a retrieval-augmented chatbot.

---

## 🧑‍🤝‍🧑 Team Setup

* **Web scraping team (2 members)**
  Scraped Moroccan educational sites and imported PDFs into Google Drive. ✅ Done.
* **Data processing team (2 members)**
  Built pipelines (with n8n) to fetch PDFs, perform OCR (Mistral API / Local Python), and output JSON.
* **You (data processing)**
  Focus on building a **robust OCR + structuring pipeline**, combining methods and scaling with Proxmox.

---

## 🛠️ Steps / Workflow

### 1. **Data Collection**

* Scrape Moroccan websites with courses, exercises, exams.
* Store all PDFs in **Google Drive** (centralized repository). ✅ Done.

### 2. **Ingestion Pipeline**

* **n8n workflow**:

  * Trigger on new PDFs in Drive.
  * Download files into pipeline. ✅ Working.

### 3. **OCR Processing**

* **PDF type detection**: digital (text layer) vs scanned (images).
* **OCR engines**:

  * Local OCR (Tesseract / PaddleOCR).
  * Cloud/API OCR (Mistral API, already tested).
* **Hybrid approach**: combine results, keep confidence scores, mark equations/tables.

### 4. **Data Structuring**

* Normalize OCR output into a **JSON schema**:

  * Metadata (doc\_id, source, subject, grade, type).
  * Pages, text, blocks (paragraphs, headings, equations, tables).
  * Quality metrics.
* Post-processing: clean headers/footers, normalize Arabic/French, group exercises with corrections.

### 5. **Scaling Infrastructure**

* Deploy OCR workers on a **Proxmox cluster**.
* Parallelize PDF processing (queue + stateless workers).
* Use **MinIO/S3** for storage of raw/processed data.
* Monitor with Prometheus/Grafana.

### 6. **Indexing & Retrieval**

* Chunk structured text (400–800 tokens).
* Store in **Vector DB (Qdrant/Weaviate)** with metadata (subject, grade, page refs).
* Add reranking model for better relevance.

### 7. **Chatbot Integration**

* Use a strong instruction-following LLM (e.g., Llama 3.1 Instruct, Qwen2.5).
* Retrieval-Augmented Generation (RAG): fetch chunks, answer questions with **citations to PDF pages**.
* Support **French + Arabic queries**.

### 8. **Evaluation & Finetuning**

* Build evaluation set (questions from Moroccan curricula).
* Metrics: Retrieval recall, OCR accuracy, answer citation correctness.
* Later: finetune LLM for Moroccan education style (optional).

---

## ✅ Current Status

* PDFs scraped and stored in Drive.
* n8n connected to Google Drive → successfully downloading PDFs.
* OCR phase: exploring **robust pipeline** (local + API ensemble).
* Next: build **OCR Gateway service** + structured JSON output.

---

# OCR Engines Comparison

| **Model / API**                  | **How it works**                                                                    | **Languages**                                          | **Strengths**                                                                                                       | **Weaknesses**                                                                                                        | **Speed**                               | **Accuracy (benchmarks\*)**                                                    | **Best Use Case**                                                  |
| -------------------------------- | ----------------------------------------------------------------------------------- | ------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- | --------------------------------------- | ------------------------------------------------------------------------------ | ------------------------------------------------------------------ |
| **Tesseract OCR (open-source)**  | Classical OCR using LSTM neural nets + training data (“.traineddata”)               | 100+ (supports `fra`, `ara`, but weaker in mixed text) | - Free & offline<br>- Lightweight (CPU-only)<br>- Easy to run everywhere                                            | - Struggles on low-quality scans<br>- Weak with Arabic ligatures<br>- Poor with complex layouts (tables, math)        | Medium (1–3s per page on CPU)           | CER \~3–5% (English/French clean text)<br>CER >10% on low-quality Arabic scans | Quick baseline, resource-limited deployments                       |
| **PaddleOCR (PPOCR v4)**         | Deep CNN + transformer-based text detection + recognition (from Baidu PaddlePaddle) | 80+ (very good FR/AR mix)                              | - Multilingual, good FR/AR<br>- Strong layout & handwriting<br>- Open-source, GPU-accelerated<br>- Active community | - Heavier than Tesseract<br>- More setup (Docker or Conda)                                                            | Fast with GPU (<1s/page), medium on CPU | CER \~1–3% multilingual<br>Much better than Tesseract on AR/FR mix             | Robust local OCR for French/Arabic PDFs                            |
| **DocTR (Mindee)**               | Transformer-based OCR pipeline, detects text regions then transcribes               | 40+ (good FR/EN, Arabic fair)                          | - Python-native, easy API<br>- Preserves structure (blocks, lines)                                                  | - Less robust Arabic than PaddleOCR<br>- Still maturing                                                               | Medium (GPU helps)                      | CER \~2–4% FR<br>Weaker on AR script                                           | Good when you want structured output for indexing                  |
| **Google Vision API**            | Cloud API, CNN + proprietary models                                                 | 100+                                                   | - Very high accuracy<br>- Handles handwriting, math symbols fairly well<br>- Auto-detect language                   | - Paid<br>- Latency (API call per page)<br>- Data leaves your system                                                  | Fast (cloud infra)                      | CER <1% FR/EN<br>AR also good                                                  | High-accuracy OCR when cost allowed                                |
| **Azure Read (Form Recognizer)** | Transformer-based cloud OCR                                                         | 200+                                                   | - Very strong layout parsing<br>- Handles tables, forms                                                             | - Paid<br>- Latency<br>- Not as good for math                                                                         | Fast (cloud infra)                      | CER \~1% FR/EN                                                                 | Complex docs with tables, forms                                    |
| **Mistral API (OCR wrapper)**    | Uses Mistral LLM with vision input to “read” page images                            | Multilingual (FR/AR, math text possible)               | - Can extract **semantics** (not just raw text)<br>- Robust to noisy scans<br>- Flexible JSON output                | - Expensive vs local OCR<br>- Slower (model inference per page)<br>- Less consistent on full books (LLMs hallucinate) | Slower (several sec/page)               | CER \~1–2% (small scale eval)<br>Best on mixed layout & noisy scans            | Semantic OCR + smart structuring (courses, exercises, corrections) |

---

\* **CER (Character Error Rate)** values are approximate, based on published benchmarks and community reports. They vary heavily by input quality (clean digital vs scanned, French vs Arabic, math vs plain text).

---

# Key Insights for You

* **Tesseract**: good free baseline, but weak on Arabic and noisy scans.
* **PaddleOCR**: best local option for **FR/AR educational PDFs** — robust, open-source, GPU-friendly.
* **DocTR**: easier integration, but slightly weaker than PaddleOCR in Arabic.
* **Google Vision / Azure**: enterprise-grade, but cost + data leaves Morocco.
* **Mistral API**: not just OCR — it can **understand** and restructure content (exercises, questions, answers) into JSON directly. Great as a “semantic layer” on top of raw OCR.

---

👉 My recommendation for a **robust hybrid solution**:

* **Primary engine**: **PaddleOCR** (local, scalable on Proxmox, good FR/AR).
* **Fallback/semantic pass**: **Mistral API** (for tricky pages, semantic structuring, math-heavy or noisy scans).
* **Baseline backup**: **Tesseract** (very light, runs anywhere, no API cost).

---

🧭 High‑Level Architecture (Hybrid OCR)

```mermaid
flowchart LR
  A[Google Drive Folder] --> B[List PDFs]
  B --> C[Download PDF]
  C --> D[Detect type and language]
  D --> E{Route}
  E --> F[Local OCR]
  E --> G[API OCR Mistral]
  F --> H[Ensemble merge]
  G --> H
  H --> I[Extracted text]
```

```mermaid
sequenceDiagram
  participant Drive
  participant n8n
  participant Gateway
  participant LocalOCR
  participant MistralAPI

  Drive->>n8n: New or updated PDFs
  n8n->>Drive: List all PDFs in folder
  loop each PDF
    n8n->>Drive: Download PDF
    n8n->>Gateway: Send PDF
    Gateway->>Gateway: Detect type and language
    alt mixed language or math heavy
      Gateway->>LocalOCR: OCR pages
      Gateway->>MistralAPI: OCR pages
      Gateway->>n8n: Return extracted text merged
    else normal
      Gateway->>LocalOCR: OCR pages
      Gateway->>n8n: Return extracted text
    end
  end

```
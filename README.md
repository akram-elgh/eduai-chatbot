# Moroccan Learning OCR Gateway (PaddleOCR)

Lightweight OCR gateway that accepts a PDF via HTTP POST, runs PaddleOCR per page, and returns a "processed PDF" which contains the original pages plus one or more text pages with the OCRed text. Optional output: JSON with page-level OCR and bounding boxes.

Key features
- POST /ocr - upload a PDF and get back a processed PDF (searchable-text pages appended) or JSON
- Designed to be called from n8n (upload PDF in the multipart/form-data request)

Notes & prerequisites
- Requires poppler (for pdf2image) and a working PaddleOCR / paddlepaddle install.
- This repo avoids importing heavy OCR packages at module import time so the app can start quickly; PaddleOCR is imported when the endpoint runs.

Quick start (Linux)

Install system deps (Ubuntu/Debian):
```bash
sudo apt update
sudo apt install -y poppler-utils
```

Create virtualenv and install Python deps:
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Start the server:
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Example n8n HTTP Request node
- Method: POST
- URL: http://<OCR_HOST>:8000/ocr
- Body: form-data
  - Key: file (type: file) — attach the PDF
  - Key: output (type: text) — optional: `pdf` (default) or `json`

The endpoint responds with Content-Type `application/pdf` (processed PDF) or `application/json`.

See code in `app/` for implementation details.

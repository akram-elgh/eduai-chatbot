from fastapi import FastAPI, Request, UploadFile, File, HTTPException
from fastapi.responses import FileResponse
import tempfile
import os
import shutil
from pathlib import Path
from starlette.background import BackgroundTask
import magic
from app.ocr_processor import OCRProcessor

app = FastAPI(title="Multilingual OCR Service", version="1.0.0")

# Initialize OCR processor
ocr_processor = OCRProcessor(use_gpu=False, make_text_pdf=True)

def _cleanup_tmpdir(tmpdir: str):
    shutil.rmtree(tmpdir, ignore_errors=True)

@app.post("/ocr/process")
async def process_pdf(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    # keep temp dir alive until after response completes
    tmpdir = tempfile.mkdtemp(prefix="ocrsvc_")
    try:
        input_path = os.path.join(tmpdir, file.filename)
        with open(input_path, "wb") as f:
            shutil.copyfileobj(file.file, f)

        if magic.from_file(input_path, mime=True) != "application/pdf":
            raise HTTPException(status_code=400, detail="Invalid PDF file")

        result = ocr_processor.process_pdf(input_path, tmpdir)
        out_path = result["pdf_path"]
        if not os.path.exists(out_path):
            raise HTTPException(status_code=500, detail="Processing failed")

        # IMPORTANT: defer deletion of tmpdir until after response finishes
        return FileResponse(
            out_path,
            media_type="application/pdf",
            filename=f"processed_{file.filename}",
            background=BackgroundTask(_cleanup_tmpdir, tmpdir),
            headers={"Content-Disposition": f'attachment; filename="processed_{file.filename}"'}
        )
    except HTTPException:
        _cleanup_tmpdir(tmpdir)
        raise
    except Exception as e:
        _cleanup_tmpdir(tmpdir)
        # log full traceback for debugging
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Processing error: {e}")
@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "service": "OCR Service"}

@app.get("/")
async def root():
    """Root endpoint with service info"""
    return {
        "service": "Multilingual OCR Service",
        "version": "1.0.0",
        "endpoints": {
            "process": "/ocr/process",
            "health": "/health"
        }
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

# pip install pymupdf paddleocr pillow rapidfuzz langid ocrmypdf  (ocrmypdf optional)
import io, os, json, logging, hashlib
from typing import Dict, Any, List, Tuple
from concurrent.futures import ProcessPoolExecutor, as_completed

import fitz  # PyMuPDF
import numpy as np
from PIL import Image
from paddleocr import PaddleOCR
from rapidfuzz.distance import Levenshtein
import langid

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

def _has_arabic_chars(s: str) -> bool:
    # quick heuristic to detect Arabic
    for ch in s:
        if '\u0600' <= ch <= '\u06FF' or '\u0750' <= ch <= '\u077F' or '\u08A0' <= ch <= '\u08FF':
            return True
    return False

class OCRProcessor:
    def __init__(self, use_gpu: bool = False, make_text_pdf: bool = False):
        """
        use_gpu: set True if you have CUDA and PaddleOCR compiled for it
        make_text_pdf: if True, post-process with ocrmypdf to add a searchable text layer
        """
        self.use_gpu = use_gpu
        self.make_text_pdf = make_text_pdf
        self._ocr_cache: Dict[str, PaddleOCR] = {}   # lazy models
        logger.info("OCRProcessor ready (gpu=%s, text_pdf=%s)", use_gpu, make_text_pdf)

    def _ocr(self, img_np: np.ndarray, lang: str) -> Tuple[List[Dict], float]:
        """Run PaddleOCR once and return lines + avg confidence."""
        if lang not in self._ocr_cache:
            logger.info("Loading PaddleOCR model: %s", lang)
            self._ocr_cache[lang] = PaddleOCR(use_angle_cls=True, lang=lang, show_log=False, use_gpu=self.use_gpu)

        result = self._ocr_cache[lang].ocr(img_np, cls=True)
        lines = []
        confs = []
        if result and result[0]:
            for bbox, (text, conf) in result[0]:
                if text and conf is not None:
                    lines.append({"bbox": bbox, "text": text, "conf": float(conf), "lang": lang})
                    confs.append(float(conf))
        avg_conf = float(np.mean(confs)) if confs else 0.0
        return lines, avg_conf

    def _render_page(self, doc, i: int, dpi: int = 240) -> np.ndarray:
        """Render a PDF page to a numpy RGB array quickly (PyMuPDF)."""
        page = doc.load_page(i)
        # scale by DPI (72 default units)
        zoom = dpi / 72.0
        mat = fitz.Matrix(zoom, zoom)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        return np.asarray(img)

    def _page_has_text_layer(self, page) -> bool:
        # if page already has real text, we can skip OCR for that page
        # (still OCR images-in-PDF later if needed)
        txt = page.get_text("text", flags=fitz.TEXT_PRESERVE_LIGATURES)
        return bool(txt and len(txt.strip()) > 30)

    def _process_page(self, pdf_path: str, page_index: int) -> Dict:
        with fitz.open(pdf_path) as doc:
            page = doc.load_page(page_index)
            # If there is a text layer, prefer it (fast path)
            text_layer = page.get_text("text", flags=fitz.TEXT_PRESERVE_LIGATURES)
            if text_layer and len(text_layer.strip()) > 60:
                return {
                    "page": page.number + 1,
                    "text": text_layer,
                    "lines": [],
                    "avg_conf": 1.0,
                    "method": "text-layer"
                }

            # Render once → try FR first (covers Latin languages incl. French)
            img_np = self._render_page(doc, page_index, dpi=240)  # 240 dpi is plenty for speed+quality
            fr_lines, fr_conf = self._ocr(img_np, "fr")

            # Quick decision: if Arabic present or low confidence, run AR too
            sample_text = " ".join(l["text"] for l in fr_lines[:20])
            need_ar = fr_conf < 0.82 or _has_arabic_chars(sample_text) or langid.classify(sample_text or "")[0] == "ar"

            if need_ar:
                ar_lines, ar_conf = self._ocr(img_np, "ar")
                # simple merge: take lines with higher conf per approximate position
                merged = self._merge_lines(fr_lines, ar_lines)
                avg_conf = np.mean([l["conf"] for l in merged]) if merged else max(fr_conf, ar_conf)
                return {
                    "page": page.number + 1,
                    "text": " ".join([l["text"] for l in merged]),
                    "lines": merged,
                    "avg_conf": float(avg_conf),
                    "method": "fr+ar"
                }
            else:
                return {
                    "page": page.number + 1,
                    "text": " ".join([l["text"] for l in fr_lines]),
                    "lines": fr_lines,
                    "avg_conf": float(fr_conf),
                    "method": "fr"
                }

    @staticmethod
    def _merge_lines(a: List[Dict], b: List[Dict]) -> List[Dict]:
        """Greedy merge by bbox proximity: choose higher confidence per region."""
        if not a: return b
        if not b: return a

        merged = []
        used_b = set()

        def iou(box1, box2) -> float:
            # bbox comes as 4 points; convert to x0,y0,x1,y1
            def to_rect(bb):
                xs = [p[0] for p in bb]; ys = [p[1] for p in bb]
                return min(xs), min(ys), max(xs), max(ys)
            x0,y0,x1,y1 = to_rect(box1); X0,Y0,X1,Y1 = to_rect(box2)
            inter_x0, inter_y0 = max(x0,X0), max(y0,Y0)
            inter_x1, inter_y1 = min(x1,X1), min(y1,Y1)
            if inter_x0 >= inter_x1 or inter_y0 >= inter_y1:
                return 0.0
            inter = (inter_x1 - inter_x0) * (inter_y1 - inter_y0)
            a1 = (x1-x0)*(y1-y0); a2=(X1-X0)*(Y1-Y0)
            return inter / float(a1 + a2 - inter + 1e-6)

        for i, la in enumerate(a):
            best_j, best_iou = -1, 0.0
            for j, lb in enumerate(b):
                if j in used_b: continue
                v = iou(la["bbox"], lb["bbox"])
                if v > best_iou:
                    best_iou, best_j = v, j
            if best_j == -1 or best_iou < 0.5:
                merged.append(la)
            else:
                lb = b[best_j]
                used_b.add(best_j)
                merged.append(la if la["conf"] >= lb["conf"] else lb)

        # append unmatched b
        for j, lb in enumerate(b):
            if j not in used_b:
                merged.append(lb)
        # sort roughly by reading order (y, then x)
        merged.sort(key=lambda l: (min(p[1] for p in l["bbox"]), min(p[0] for p in l["bbox"])))
        return merged

    def process_pdf(self, input_pdf_path: str, work_dir: str) -> Dict[str, Any]:
        """Fast, mixed‑language PDF OCR with page‑level routing and parallelism."""
        logger.info("Start OCR: %s", input_pdf_path)
        with fitz.open(input_pdf_path) as doc:
            total_pages = doc.page_count

        # Parallel over pages
        results: List[Dict] = []
        max_workers = min(os.cpu_count() or 2, 8)  # sensible cap
        with ProcessPoolExecutor(max_workers=max_workers) as ex:
            futs = [ex.submit(self._process_page, input_pdf_path, i) for i in range(total_pages)]
            for f in as_completed(futs):
                results.append(f.result())

        # keep in order
        results.sort(key=lambda r: r["page"])

        ocr_json = {
            "doc": os.path.basename(input_pdf_path),
            "total_pages": total_pages,
            "pages": results,
            "avg_conf": float(np.mean([p["avg_conf"] for p in results])) if results else 0.0
        }

        # Optional: make a searchable text-layer PDF with ocrmypdf (fast, compiled)
        out_pdf_path = os.path.join(work_dir, f"processed_{os.path.basename(input_pdf_path)}")
        if self.make_text_pdf:
            try:
                # requires: apt-get install ocrmypdf tesseract-ocr tesseract-ocr-ara tesseract-ocr-fra
                import ocrmypdf, tempfile, shutil
                tmp_out = out_pdf_path + ".tmp.pdf"
                ocrmypdf.ocr(
                    input_pdf_path, tmp_out,
                    skip_text=True,  # don’t OCR pages that already have text
                    language="fra+ara",
                    optimize=3,
                    force_ocr=True
                )
                os.replace(tmp_out, out_pdf_path)
            except Exception as e:
                logger.warning("ocrmypdf failed, returning original PDF: %s", e)
                out_pdf_path = input_pdf_path  # fallback fast path
        else:
            # development mode: just return original PDF to save time
            out_pdf_path = input_pdf_path

        return {
            "pdf_path": out_pdf_path,
            "json": ocr_json,
            "status": "success",
            "total_pages": total_pages,
            "avg_conf": ocr_json["avg_conf"],
            "total_text_regions": sum(len(p.get("lines", [])) for p in results)
        }

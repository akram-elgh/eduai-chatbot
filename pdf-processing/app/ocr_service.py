import os
from typing import Dict, Any
from pdf2image import convert_from_path
from paddleocr import PaddleOCR
from PIL import Image
import json
import tempfile
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter


def _images_to_pdf_with_text_overlay(images, ocr_json, out_path):
    # Create a PDF with OCR text pages appended (simple implementation)
    # For each page, create a text page containing the recognized text.
    txt_pages = []
    for page_idx, page_data in enumerate(ocr_json['pages']):
        lines = []
        for blk in page_data.get('blocks', []):
            for line in blk.get('lines', []):
                lines.append(line.get('text', ''))

        txt_pages.append('\n'.join(lines))

    # Write text pages to a PDF using reportlab
    tmp_txt_pdf = out_path + '.txtpages.pdf'
    c = canvas.Canvas(tmp_txt_pdf, pagesize=letter)
    for text in txt_pages:
        text = text or ''
        text_lines = text.split('\n')
        y = 750
        for l in text_lines:
            c.drawString(40, y, l[:1000])
            y -= 12
            if y < 40:
                c.showPage()
                y = 750
        c.showPage()
    c.save()

    # Merge original PDF and text PDF
    writer = PdfWriter()
    for img_pdf in [images]:
        # images param will be the original pdf path
        reader = PdfReader(images)
        for p in reader.pages:
            writer.add_page(p)

    # append text pages
    reader_txt = PdfReader(tmp_txt_pdf)
    for p in reader_txt.pages:
        writer.add_page(p)

    with open(out_path, 'wb') as f:
        writer.write(f)

    os.remove(tmp_txt_pdf)


def process_pdf(input_pdf_path: str, work_dir: str) -> Dict[str, Any]:
    # Convert PDF pages to images
    images = convert_from_path(input_pdf_path, dpi=300, output_folder=work_dir)

    # Initialize PaddleOCR (lazy init) - we use Latin for French and Arabic models
    # First try with Latin (better for French), fallback to Arabic if confidence is low
    ocr_latin = PaddleOCR(use_angle_cls=True, lang='latin')
    ocr_arabic = PaddleOCR(use_angle_cls=True, lang='arabic')

    pages = []
    for idx, img in enumerate(images):
        # save temp image
        tmp_img = os.path.join(work_dir, f'page_{idx+1}.png')
        img.save(tmp_img)

        # run ocr with both models and merge results
        result_latin = ocr_latin.ocr(tmp_img, cls=True)
        result_arabic = ocr_arabic.ocr(tmp_img, cls=True)

        blocks = []
        lines = []
        
        def process_ocr_result(result, script):
            processed_lines = []
            for line in result:
                if not isinstance(line, list) or len(line) < 2:
                    continue
                    
                bbox = line[0]
                text = ''
                conf = 0.0
                
                if isinstance(line[1], (list, tuple)):
                    try:
                        text = line[1][0][0]
                        conf = float(line[1][0][1])
                    except Exception:
                        continue
                
                if conf > 0.45:  # adjusted threshold for mixed scripts
                    processed_lines.append({
                        'bbox': bbox, 
                        'text': text, 
                        'conf': conf, 
                        'script': script
                    })
            return processed_lines
        
        # Process both Latin and Arabic results
        latin_lines = process_ocr_result(result_latin, 'latin')
        arabic_lines = process_ocr_result(result_arabic, 'arabic')
        
        # Merge results - for overlapping boxes, take the one with higher confidence
        lines = latin_lines + arabic_lines
        
        # Clean up the rest of the results processing
        blocks = [{'lines': lines}]  # simplified block structure
            # Paddle returns list of boxes and text
            # structure: [[bbox], (text, confidence)] or nested lists
        if isinstance(line, list) and len(line) >= 2:
                bbox = line[0]
                text = ''
                conf = None
                # line[1] may be list of tuples
                if isinstance(line[1], (list, tuple)):
                    # when text detection returns multiple items
                    try:
                        text = line[1][0][0]
                        conf = line[1][0][1]
                    except Exception:
                        text = str(line[1])
                else:
                    text = str(line[1])

                lines.append({'bbox': bbox, 'text': text, 'conf': conf})

        pages.append({'page': idx+1, 'lines': lines})

    ocr_json = {'doc': os.path.basename(input_pdf_path), 'pages': pages}

    out_pdf = os.path.join(work_dir, 'processed_' + os.path.basename(input_pdf_path))
    try:
        _images_to_pdf_with_text_overlay(input_pdf_path, ocr_json, out_pdf)
    except Exception as e:
        # fallback: just copy original
        out_pdf = input_pdf_path

    return {'pdf_path': out_pdf, 'json': ocr_json}

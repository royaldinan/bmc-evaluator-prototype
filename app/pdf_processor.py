from pathlib import Path
from typing import Dict, List, Any
import fitz  # PyMuPDF
import numpy as np
from PIL import Image


def estimate_sharpness(image_path: Path) -> float:
    """Estimasi ketajaman gambar sederhana (varians gradien) untuk deteksi halaman sangat buram."""
    with Image.open(image_path).convert("L") as img:
        img.thumbnail((800, 800))
        arr = np.asarray(img, dtype=np.float32)
        if arr.shape[0] < 3 or arr.shape[1] < 3:
            return 0.0
        gx = np.diff(arr, axis=1)
        gy = np.diff(arr, axis=0)
        return float(np.var(gx) + np.var(gy))


def render_pdf_pages(
    pdf_path: Path,
    output_dir: Path,
    dpi: int = 150,
    max_pages: int = 40,
) -> Dict[str, Any]:
    """Tahap 1: Render seluruh halaman PDF ke gambar PNG + profiling metadata."""
    output_dir.mkdir(parents=True, exist_ok=True)
    result: Dict[str, Any] = {
        "is_corrupt": False,
        "error": None,
        "page_count": 0,
        "is_flattened": True,
        "fonts_detected": [],
        "pages": [],
        "blurry_pages": [],
    }

    try:
        doc = fitz.open(pdf_path)
    except Exception as exc:
        result["is_corrupt"] = True
        result["error"] = f"PDF tidak dapat dibuka (korup/format salah): {exc}"
        return result

    if doc.needs_pass:
        doc.close()
        result["is_corrupt"] = True
        result["error"] = "PDF terkunci password."
        return result

    result["page_count"] = len(doc)
    if len(doc) == 0:
        doc.close()
        result["is_corrupt"] = True
        result["error"] = "PDF tidak memiliki halaman."
        return result

    fonts_set = set()
    total_text_chars = 0
    pages_to_render = min(len(doc), max_pages)
    scale = dpi / 72.0
    matrix = fitz.Matrix(scale, scale)

    for idx in range(pages_to_render):
        page = doc[idx]
        page_num = idx + 1
        text = page.get_text("text").strip()
        total_text_chars += len(text)

        for f in page.get_fonts(full=True):
            if len(f) > 3 and f[3]:
                raw_font = str(f[3])
                clean_font = raw_font.split("+")[-1]
                fonts_set.add(clean_font)

        pix = page.get_pixmap(matrix=matrix, alpha=False)
        img_name = f"page_{page_num:02d}_{dpi}dpi.png"
        img_path = output_dir / img_name
        pix.save(str(img_path))

        sharpness = estimate_sharpness(img_path)
        is_blurry = sharpness < 28.0 and len(text) < 20
        if is_blurry:
            result["blurry_pages"].append(page_num)

        result["pages"].append({
            "page_num": page_num,
            "image_path": str(img_path),
            "image_name": img_name,
            "text_preview": text[:600],
            "sharpness": round(sharpness, 1),
            "is_blurry": is_blurry,
        })

    doc.close()
    result["fonts_detected"] = sorted(fonts_set)
    result["is_flattened"] = total_text_chars < 50
    return result


def render_high_res_pages(
    pdf_path: Path,
    output_dir: Path,
    page_numbers: List[int],
    dpi: int = 300,
) -> Dict[int, str]:
    """Tahap 2 (Pass 2): Render ulang halaman kritis (BMC & Prototype) di 300 DPI."""
    rendered: Dict[int, str] = {}
    if not page_numbers:
        return rendered

    output_dir.mkdir(parents=True, exist_ok=True)
    doc = fitz.open(pdf_path)
    scale = dpi / 72.0
    matrix = fitz.Matrix(scale, scale)

    for pnum in sorted(set(page_numbers)):
        if 1 <= pnum <= len(doc):
            pix = doc[pnum - 1].get_pixmap(matrix=matrix, alpha=False)
            out_path = output_dir / f"page_{pnum:02d}_{dpi}dpi.png"
            pix.save(str(out_path))
            rendered[pnum] = str(out_path)

    doc.close()
    return rendered

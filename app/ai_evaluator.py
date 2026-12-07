import base64
import json
import os
from pathlib import Path
from typing import Dict, Any, List
from PIL import Image

from app.schemas import Pass1IndexingResult, Pass2AuditResult


def _encode_image_b64(path: str) -> str:
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("ascii")


def _demo_pass1(page_count: int) -> Dict[str, Any]:
    return Pass1IndexingResult(
        has_cover=True,
        cover_pages=[1],
        has_study_case=page_count >= 2,
        study_case_pages=[2] if page_count >= 2 else [],
        has_bmc=page_count >= 3,
        bmc_pages=[min(3, page_count)],
        has_prototype=page_count >= 4,
        prototype_pages=[min(4, page_count)] if page_count >= 4 else [],
        bmc_unreadable_blur=False,
        prototype_unreadable_blur=False,
        notes="Mode Demo aktif (tanpa memanggil API AI).",
    ).model_dump()


def _demo_pass2(pass1: Dict[str, Any]) -> Dict[str, Any]:
    return Pass2AuditResult(
        kesesuaian_tema={"score": 2, "evidence_pages": pass1.get("cover_pages", [1]), "reason": "[Demo] Topik sesuai dengan tema umum."},
        study_case={"score": 2, "evidence_pages": pass1.get("study_case_pages", [1]), "reason": "[Demo] Masalah cukup jelas dengan gambaran solusi."},
        bmc_kelengkapan={"score": 3 if pass1.get("has_bmc") else 0, "evidence_pages": pass1.get("bmc_pages", []), "reason": "[Demo] 9 blok BMC terdeteksi rapi."},
        bmc_koherensi={"score": 2 if pass1.get("has_bmc") else 0, "evidence_pages": pass1.get("bmc_pages", []), "reason": "[Demo] Alur nilai dan pendapatan cukup selaras."},
        prototype={"score": 2 if pass1.get("has_prototype") else 0, "evidence_pages": pass1.get("prototype_pages", []), "reason": "[Demo] Mockup tampilan utama terlihat jelas."},
        bonus_analisis_kompetitor=True,
        bonus_proyeksi_keuangan=False,
        bonus_validasi_user=True,
        strengths=["[Demo] Struktur presentasi mudah diikuti.", "[Demo] Blok BMC tersusun jelas."],
        weaknesses=["[Demo] Proyeksi keuangan belum dicantumkan."],
        logic_gaps=[],
    ).model_dump()


def _call_gemini(prompt: str, image_paths: List[str], schema_cls):
    from google import genai
    from google.genai import types

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise ValueError("GEMINI_API_KEY belum diisi di file .env")

    model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
    client = genai.Client(api_key=api_key)

    contents: List[Any] = [prompt]
    for p in image_paths:
        if Path(p).is_file():
            contents.append(Image.open(p))

    response = client.models.generate_content(
        model=model_name,
        contents=contents,
        config=types.GenerateContentConfig(
            temperature=0.0,
            response_mime_type="application/json",
            response_schema=schema_cls,
        ),
    )
    return json.loads(response.text)


def _call_openai_compat(prompt: str, image_paths: List[str], schema_cls):
    from openai import OpenAI

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    base_url = os.getenv("OPENAI_BASE_URL", "https://api.deepseek.com/v1").strip()
    model_name = os.getenv("OPENAI_MODEL", "deepseek-chat").strip()
    if not api_key:
        raise ValueError("OPENAI_API_KEY belum diisi di file .env")

    client = OpenAI(api_key=api_key, base_url=base_url)
    schema_hint = json.dumps(schema_cls.model_json_schema(), ensure_ascii=False)
    user_content: List[Dict[str, Any]] = [
        {"type": "text", "text": f"{prompt}\n\nWajib balas HANYA JSON valid sesuai schema ini:\n{schema_hint}"}
    ]
    for p in image_paths[:8]:
        if Path(p).is_file():
            b64 = _encode_image_b64(p)
            user_content.append({
                "type": "image_url",
                "image_url": {"url": f"data:image/png;base64,{b64}"}
            })

    resp = client.chat.completions.create(
        model=model_name,
        temperature=0.0,
        response_format={"type": "json_object"},
        messages=[{"role": "user", "content": user_content}],
    )
    return json.loads(resp.choices[0].message.content)


def run_pass1_indexing(pdf_profile: Dict[str, Any]) -> Dict[str, Any]:
    if os.getenv("DEMO_MODE", "false").lower() == "true":
        return _demo_pass1(pdf_profile.get("page_count", 0))

    pages = pdf_profile.get("pages", [])
    image_paths = [p["image_path"] for p in pages]
    page_list_desc = "\n".join(
        f"- Halaman {p['page_num']}: {p['text_preview'][:160]}" for p in pages
    )

    prompt = (
        "Kamu adalah pemeriksa dokumen pitch deck proposal bisnis. "
        "Gambar yang diberikan adalah urutan halaman PDF mulai dari Halaman 1. "
        "Tugasmu HANYA memetakan nomor halaman (1-indexed) untuk 4 elemen wajib: "
        "1) Halaman Pembuka (Cover), 2) Study Case / Masalah, 3) Business Model Canvas (BMC 9 blok), "
        "4) Prototype / Wireframe / Mockup UI. "
        "Tandai bmc_unreadable_blur=true jika halaman BMC ada namun gambarnya terlalu buram/pecah sampai teks tidak terbaca. "
        "Jangan mengarang halaman yang tidak ada.\n\n"
        f"Ringkasan teks tiap halaman:\n{page_list_desc}"
    )

    provider = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
    if provider == "openai_compat":
        return _call_openai_compat(prompt, image_paths, Pass1IndexingResult)
    return _call_gemini(prompt, image_paths, Pass1IndexingResult)


def run_pass2_audit(
    pdf_profile: Dict[str, Any],
    pass1: Dict[str, Any],
    high_res_paths: Dict[int, str],
    rubric: Dict[str, Any],
) -> Dict[str, Any]:
    if os.getenv("DEMO_MODE", "false").lower() == "true":
        return _demo_pass2(pass1)

    # Gabungkan gambar standar + ganti halaman kritis dengan versi 300 DPI
    image_paths: List[str] = []
    for p in pdf_profile.get("pages", []):
        pnum = p["page_num"]
        image_paths.append(high_res_paths.get(pnum, p["image_path"]))

    rubric_text = json.dumps(rubric["criteria"], ensure_ascii=False, indent=2)
    prompt = (
        "Kamu adalah auditor substansi pitch deck proposal bisnis yang objektif dan berbasis bukti. "
        "DILARANG menghitung nilai total 0-100. Tugasmu HANYA mengisi skor diskrit (0, 1, 2, atau 3) "
        "untuk setiap kriteria berdasarkan panduan rubrik berikut, menyertakan nomor halaman bukti (1-indexed), "
        "mengecek kriteria nilai plus (analisis kompetitor, proyeksi keuangan, validasi user), "
        "serta menuliskan kelebihan, kekurangan, dan celah logika (jika ada kontradiksi antara masalah, prototype, dan BMC).\n\n"
        f"Hasil pemetaan halaman Pass 1:\n{json.dumps(pass1, ensure_ascii=False)}\n\n"
        f"Panduan Rubrik (skala 0-3):\n{rubric_text}"
    )

    provider = os.getenv("LLM_PROVIDER", "gemini").strip().lower()
    if provider == "openai_compat":
        return _call_openai_compat(prompt, image_paths, Pass2AuditResult)
    return _call_gemini(prompt, image_paths, Pass2AuditResult)

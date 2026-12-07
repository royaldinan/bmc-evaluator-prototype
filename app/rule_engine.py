import json
from pathlib import Path
from typing import Dict, Any, List, Optional

RUBRIC_PATH = Path(__file__).resolve().parent.parent / "config" / "rubric.json"


def load_rubric(path: Path = RUBRIC_PATH) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def evaluate_rules(
    pdf_profile: Dict[str, Any],
    pass1: Optional[Dict[str, Any]],
    pass2: Optional[Dict[str, Any]],
    rubric: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Tahap 3B: Rule Engine 100% Deterministik (Kode Python, bukan AI).
    - Jika file korup/buram: tetap dinilai otomatis (bagian tidak terbaca = 0 sehingga ranking anjlok)
      dan diberi flag PERLU_CEK_MANUAL tanpa menahan antrean.
    - Jika salah satu syarat wajib tidak ada: status KNOCKOUT (Hard Cut).
    - Jika lolos syarat wajib: hitung total skor dari rubrik diskrit 0-3 + nilai tambah.
    """
    rubric = rubric or load_rubric()
    flags: List[str] = []
    missing_mandatory: List[str] = []

    if pdf_profile.get("is_corrupt"):
        flags.append("PERLU_CEK_MANUAL: File PDF korup/terkunci")
        return {
            "status": "PERLU_CEK_MANUAL",
            "flags": flags,
            "missing_mandatory": ["file_tidak_terbaca"],
            "base_score": 0.0,
            "bonus_score": 0.0,
            "final_score": 0.0,
            "scorecard": {},
            "strengths": [],
            "weaknesses": [pdf_profile.get("error") or "File PDF gagal dibaca oleh sistem."],
            "logic_gaps": [],
        }

    if not pass1 or not pass2:
        flags.append("PERLU_CEK_MANUAL: Gagal ekstraksi AI")
        return {
            "status": "PERLU_CEK_MANUAL",
            "flags": flags,
            "missing_mandatory": [],
            "base_score": 0.0,
            "bonus_score": 0.0,
            "final_score": 0.0,
            "scorecard": {},
            "strengths": [],
            "weaknesses": ["Proses audit AI tidak mengembalikan hasil."],
            "logic_gaps": [],
        }

    # Cek syarat wajib
    mandatory_map = {
        "cover": pass1.get("has_cover", False),
        "study_case": pass1.get("has_study_case", False),
        "bmc": pass1.get("has_bmc", False),
        "prototype": pass1.get("has_prototype", False),
    }
    for key in rubric.get("mandatory_elements", []):
        if not mandatory_map.get(key, False):
            missing_mandatory.append(key)

    # Deteksi kondisi buram -> tetap dinilai otomatis, hanya pasang flag
    blurry_detected = False
    if pass1.get("bmc_unreadable_blur"):
        flags.append("PERLU_CEK_MANUAL: Halaman BMC buram/pecah")
        blurry_detected = True
    if pass1.get("prototype_unreadable_blur"):
        flags.append("PERLU_CEK_MANUAL: Halaman Prototype buram/pecah")
        blurry_detected = True
    if pdf_profile.get("blurry_pages"):
        flags.append(f"PERLU_CEK_MANUAL: Resolusi rendah di halaman {pdf_profile['blurry_pages']}")
        blurry_detected = True

    # Hitung skor dasar dari rubrik diskrit 0-3
    criteria_cfg = rubric["criteria"]
    scorecard: Dict[str, Any] = {}
    base_score = 0.0

    for key, cfg in criteria_cfg.items():
        item = pass2.get(key, {})
        raw_score = int(item.get("score", 0))
        raw_score = max(0, min(cfg["scale_max"], raw_score))

        # Jika halaman BMC/Prototype dinyatakan buram total, skor bagian itu 0
        if key in ("bmc_kelengkapan", "bmc_koherensi") and pass1.get("bmc_unreadable_blur"):
            raw_score = 0
        if key == "prototype" and pass1.get("prototype_unreadable_blur"):
            raw_score = 0

        weighted = round((raw_score / cfg["scale_max"]) * cfg["weight"], 2)
        base_score += weighted
        scorecard[key] = {
            "label": cfg["label"],
            "raw_score": raw_score,
            "scale_max": cfg["scale_max"],
            "weight": cfg["weight"],
            "weighted_score": weighted,
            "evidence_pages": item.get("evidence_pages", []),
            "reason": item.get("reason", ""),
        }

    # Hitung nilai tambah (A, B, C)
    bonus_cfg = rubric.get("bonus_criteria", {})
    bonus_score = 0.0
    bonus_details: Dict[str, Any] = {}
    bonus_key_map = {
        "analisis_kompetitor": "bonus_analisis_kompetitor",
        "proyeksi_keuangan": "bonus_proyeksi_keuangan",
        "validasi_user": "bonus_validasi_user",
    }
    for bkey, bcfg in bonus_cfg.items():
        earned = bool(pass2.get(bonus_key_map.get(bkey, bkey), False))
        pts = float(bcfg["points"]) if earned else 0.0
        bonus_score += pts
        bonus_details[bkey] = {
            "label": bcfg["label"],
            "earned": earned,
            "points": pts,
        }

    raw_total = min(100.0, round(base_score + bonus_score, 2))

    # Tentukan status & aturan Knockout (Hard Cut)
    if missing_mandatory:
        status = "KNOCKOUT"
        cap = float(rubric.get("knockout_max_score", 25.0))
        final_score = min(raw_total, cap)
        flags.insert(0, f"GUGUR SYARAT: Tidak ditemukan {', '.join(missing_mandatory)}")
    elif blurry_detected:
        status = "PERLU_CEK_MANUAL"
        final_score = raw_total
    else:
        status = "LOLOS"
        final_score = raw_total

    return {
        "status": status,
        "flags": flags,
        "missing_mandatory": missing_mandatory,
        "base_score": round(base_score, 2),
        "bonus_score": round(bonus_score, 2),
        "bonus_details": bonus_details,
        "final_score": round(final_score, 2),
        "scorecard": scorecard,
        "strengths": pass2.get("strengths", []),
        "weaknesses": pass2.get("weaknesses", []),
        "logic_gaps": pass2.get("logic_gaps", []),
    }


def rank_submissions(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Urutkan seluruh proposal 1..N dengan tie-breaker deterministik."""
    def sort_key(item: Dict[str, Any]):
        status_priority = 2 if item.get("status") == "LOLOS" else (1 if item.get("status") == "PERLU_CEK_MANUAL" else 0)
        sc = item.get("scorecard") or {}
        tie_bmc = sc.get("bmc_koherensi", {}).get("weighted_score", 0.0)
        tie_study = sc.get("study_case", {}).get("weighted_score", 0.0)
        tie_proto = sc.get("prototype", {}).get("weighted_score", 0.0)
        return (
            status_priority,
            float(item.get("final_score", 0.0)),
            tie_bmc,
            tie_study,
            tie_proto,
        )

    ordered = sorted(items, key=sort_key, reverse=True)
    for idx, item in enumerate(ordered, start=1):
        item["rank"] = idx
    return ordered

from typing import List, Optional, Dict
from pydantic import BaseModel, Field


class Pass1IndexingResult(BaseModel):
    has_cover: bool = Field(description="Apakah halaman pembuka/cover ditemukan")
    cover_pages: List[int] = Field(default_factory=list, description="Nomor halaman (1-indexed) cover")
    has_study_case: bool = Field(description="Apakah halaman study case / latar belakang masalah ditemukan")
    study_case_pages: List[int] = Field(default_factory=list)
    has_bmc: bool = Field(description="Apakah halaman Business Model Canvas (9 blok) ditemukan")
    bmc_pages: List[int] = Field(default_factory=list)
    has_prototype: bool = Field(description="Apakah halaman prototype / wireframe / mockup UI ditemukan")
    prototype_pages: List[int] = Field(default_factory=list)
    bmc_unreadable_blur: bool = Field(default=False, description="True jika halaman BMC ada tapi terlalu buram/pecah untuk dibaca")
    prototype_unreadable_blur: bool = Field(default=False, description="True jika halaman prototype ada tapi terlalu buram/pecah")
    notes: str = Field(default="", description="Catatan singkat hasil pemetaan halaman")


class CriterionScore(BaseModel):
    score: int = Field(ge=0, le=3, description="Skor diskrit 0, 1, 2, atau 3")
    evidence_pages: List[int] = Field(default_factory=list, description="Nomor halaman bukti (1-indexed)")
    reason: str = Field(description="Alasan singkat berbasis fakta halaman")


class Pass2AuditResult(BaseModel):
    kesesuaian_tema: CriterionScore
    study_case: CriterionScore
    bmc_kelengkapan: CriterionScore
    bmc_koherensi: CriterionScore
    prototype: CriterionScore
    bonus_analisis_kompetitor: bool = False
    bonus_proyeksi_keuangan: bool = False
    bonus_validasi_user: bool = False
    strengths: List[str] = Field(default_factory=list, description="2-3 poin kelebihan utama")
    weaknesses: List[str] = Field(default_factory=list, description="2-3 poin kekurangan utama")
    logic_gaps: List[str] = Field(default_factory=list, description="Celah logika antar bagian jika ada")

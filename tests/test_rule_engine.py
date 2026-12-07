import unittest
from app.rule_engine import evaluate_rules, rank_submissions


class TestRuleEngine(unittest.TestCase):
    def setUp(self):
        self.ok_profile = {"is_corrupt": False, "blurry_pages": []}
        self.ok_pass1 = {
            "has_cover": True,
            "has_study_case": True,
            "has_bmc": True,
            "has_prototype": True,
            "bmc_unreadable_blur": False,
            "prototype_unreadable_blur": False,
        }
        self.ok_pass2 = {
            "kesesuaian_tema": {"score": 3, "evidence_pages": [1], "reason": "Sesuai"},
            "study_case": {"score": 3, "evidence_pages": [2], "reason": "Tajam"},
            "bmc_kelengkapan": {"score": 3, "evidence_pages": [3], "reason": "Lengkap"},
            "bmc_koherensi": {"score": 3, "evidence_pages": [3], "reason": "Koheren"},
            "prototype": {"score": 3, "evidence_pages": [4], "reason": "Jelas"},
            "bonus_analisis_kompetitor": True,
            "bonus_proyeksi_keuangan": False,
            "bonus_validasi_user": False,
            "strengths": ["Bagus"],
            "weaknesses": [],
            "logic_gaps": [],
        }

    def test_lolos_perfect_score(self):
        res = evaluate_rules(self.ok_profile, self.ok_pass1, self.ok_pass2)
        self.assertEqual(res["status"], "LOLOS")
        self.assertEqual(res["final_score"], 100.0)

    def test_knockout_missing_prototype(self):
        p1 = dict(self.ok_pass1, has_prototype=False)
        res = evaluate_rules(self.ok_profile, p1, self.ok_pass2)
        self.assertEqual(res["status"], "KNOCKOUT")
        self.assertLessEqual(res["final_score"], 25.0)
        self.assertIn("prototype", res["missing_mandatory"])

    def test_blurry_bmc_drops_score_and_flags(self):
        p1 = dict(self.ok_pass1, bmc_unreadable_blur=True)
        res = evaluate_rules(self.ok_profile, p1, self.ok_pass2)
        self.assertEqual(res["status"], "PERLU_CEK_MANUAL")
        self.assertEqual(res["scorecard"]["bmc_kelengkapan"]["raw_score"], 0)
        self.assertEqual(res["scorecard"]["bmc_koherensi"]["raw_score"], 0)
        self.assertLess(res["final_score"], 75.0)

    def test_ranking_order(self):
        a = evaluate_rules(self.ok_profile, self.ok_pass1, self.ok_pass2)
        b = evaluate_rules(self.ok_profile, dict(self.ok_pass1, has_prototype=False), self.ok_pass2)
        ranked = rank_submissions([b, a])
        self.assertEqual(ranked[0]["status"], "LOLOS")
        self.assertEqual(ranked[0]["rank"], 1)
        self.assertEqual(ranked[1]["rank"], 2)


if __name__ == "__main__":
    unittest.main()

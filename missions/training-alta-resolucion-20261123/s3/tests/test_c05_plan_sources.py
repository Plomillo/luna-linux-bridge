import unittest

from metagente_luna_s4.c05_plan_sources import resolve_control_source


class C05PlanSourceTests(unittest.TestCase):
    def test_resolves_explicit_add_line_without_changing_legacy_provenance(self):
        lines=['_add("MGL5-INF-0067", "negative", "dex_header", {}, "reject")']
        self.assertEqual(resolve_control_source("MGL5-INF-0067","negative",lines),
            {"source_kind":"EXPLICIT_ADD","catalog_line":1})

    def test_resolves_generated_d08_control_through_explicit_source_index(self):
        lines=[
            '"MGL5-INF-0351:negative": "d08-0351-negative",',
            'if case_id == "MGL5-INF-0351":',
            'for spec in D08_SECURITY:',
            'for kind, data in (("negative", negative), ("boundary", boundary)):',
        ]
        result=resolve_control_source("MGL5-INF-0351","negative",lines)
        self.assertEqual(result,{"source_kind":"D08_CONTROL_SOURCE_INDEX","catalog_line":1,
            "case_branch_line":2,"generator_line":3,"emission_line":4})

    def test_rejects_generated_control_without_source_index(self):
        with self.assertRaises(ValueError):
            resolve_control_source("MGL5-INF-0351","negative",["for spec in D08_SECURITY:"])
if __name__=="__main__": unittest.main()

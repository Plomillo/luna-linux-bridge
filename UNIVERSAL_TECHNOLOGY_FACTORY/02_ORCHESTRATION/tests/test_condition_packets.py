import tempfile, unittest
from pathlib import Path
from compile_v4_condition_packets import compile_packets, CONDITIONS

def plan_text():
    return "\n".join(f"### {c} — Condición {c}\nOperación específica de {c}.\n**Gate:** evidencia de {c}." for c in CONDITIONS)

class PacketCompilerTests(unittest.TestCase):
    def test_compiles_all_conditions_in_order_without_execution(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); src=root/"V4.md"; src.write_text(plan_text(),encoding="utf-8")
            result=compile_packets(src,root/"packets")
            self.assertEqual(result["count"],22)
            self.assertFalse(result["execution_started"])
            for i,c in enumerate(CONDITIONS):
                import json
                packet=json.loads((root/"packets"/f"{c}.json").read_text())
                self.assertEqual(packet["sequence_index"],i+1)
                self.assertEqual(packet["predecessor"],CONDITIONS[i-1] if i else None)
                self.assertEqual(packet["state"],"COMPILED_NOT_EXECUTED")
    def test_missing_condition_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/"V4.md"; src.write_text(plan_text().replace("### C09 — Condición C09","### C09X — Condición C09X"))
            with self.assertRaises(ValueError): compile_packets(src,Path(d)/"out")
    def test_existing_output_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); src=root/"V4.md"; src.write_text(plan_text())
            out=root/"packets"; compile_packets(src,out)
            with self.assertRaises(FileExistsError): compile_packets(src,out)

if __name__=="__main__": unittest.main()

import sys
import unittest
from pathlib import Path

UF_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UF_ROOT))

from tools.validate_spec import validate


class SpecificationIntegrityTests(unittest.TestCase):
    def test_approved_specification_is_structurally_consistent(self):
        self.assertEqual(validate(), [])


if __name__ == "__main__":
    unittest.main()

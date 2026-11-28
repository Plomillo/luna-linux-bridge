import unittest

from tools.validate_spec import validate


class SpecificationIntegrityTests(unittest.TestCase):
    def test_approved_specification_is_structurally_consistent(self):
        self.assertEqual(validate(), [])


if __name__ == "__main__":
    unittest.main()

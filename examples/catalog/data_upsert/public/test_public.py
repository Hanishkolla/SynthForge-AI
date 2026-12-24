import json
import unittest
from pathlib import Path
from solution import solve

class PublicExamples(unittest.TestCase):
    def test_examples(self):
        for case in json.loads(Path(__file__).with_name('public_cases.json').read_text()):
            with self.subTest(case=case['name']):
                self.assertEqual(solve(case['input']),case['expected'])

if __name__=='__main__':
    unittest.main()

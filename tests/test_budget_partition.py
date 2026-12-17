import unittest
from devpilot.streaming import Session

class PartitionTests(unittest.TestCase):
    def test_half_reserved(self):
        s=Session(24,24576,900)
        s.partition(1,2,50)
        for _ in range(12):
            self.assertIsNotNone(s.reserve(1024))
        self.assertIsNone(s.reserve(1024))
        self.assertIn("attempt_calls",s.refusal)
        s.partition(2,2,50)
        for _ in range(12):
            self.assertIsNotNone(s.reserve(1024))
        self.assertIsNone(s.reserve(1024))
        self.assertIn("calls",s.refusal)
        self.assertIn("tokens",s.refusal)

    def test_unused_rolls_forward(self):
        s=Session(24,24576,900)
        s.partition(1,2,50)
        for _ in range(7):
            s.reserve(1024)
        s.partition(2,2,50)
        for _ in range(17):
            self.assertIsNotNone(s.reserve(1024))
        self.assertIsNone(s.reserve(1024))

    def test_deadline_shared(self):
        s=Session(24,24576,900)
        s.deadline=0
        s.partition(2,2,50)
        self.assertIsNone(s.reserve(1024))
        self.assertIn("deadline",s.refusal)

from unittest import TestCase
from concurrent.futures import ThreadPoolExecutor
from research.phase_iv.reservations import Charge, Reservations


class Reserve(TestCase):
    def test_concurrent(self):
        ledger = Reservations(20,60,20000)
        def take(i):
            try:
                ledger.book(i,Charge(11,9))
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(6) as pool:
            self.assertEqual(sum(pool.map(take,range(21))),3)
        keys = list(ledger.pending)
        ledger.settle(keys[0],Charge(5,3,2))
        self.assertFalse(take(keys[0]))
        ledger.book(100,Charge(12,0))
        with self.assertRaises(ValueError):
            ledger.settle(100,Charge(14,0))
        self.assertIn(100,ledger.pending)

    def test_cost(self):
        ledger = Reservations(2,1000,160)
        ledger.book(1,Charge(40,10))
        with self.assertRaises(ValueError):
            ledger.book(2,Charge(1,0))
        ledger.settle(1,Charge(30,2,25))
        ledger.book(2,Charge(2,10))
        ledger.settle(2,Charge(1,1))
        self.assertEqual(ledger.snapshot(),dict(tokens=34,undiscounted_micro_cny=86,
                                                peak_estimate_micro_cny=37))
        with self.assertRaises(ValueError):
            ledger.book(3,Charge(1,1))

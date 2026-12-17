"""A charge reserve does not imply receipt, usage or a failed engineering result."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from research.cross_model_rate import allowance, meter, notice, review, service_status
from research.cross_model_v1.episode import save
from research.cross_model_v1.transport import MODELS


class Timeout(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.d = self.root/'qwen-example'
        self.d.mkdir()
        self.log = self.root/'transport.log'
        self.body = dict(model=MODELS['qwen'],messages=[],max_tokens=7000)
        save(self.d/'api-01.json',dict(response=dict(usage=dict(prompt_tokens=10,completion_tokens=3,total_tokens=13))))
        save(self.d/'api-02.json',dict(request=self.body,started=20))
        save(self.d/'review-required.json',dict(error='TimeoutError',time=200))
        self.write_log('transport.py http/client.py _read_status ssl.py\nTimeoutError: The read operation timed out')

    def write_log(self,text):
        self.log.write_text(text)
        os.utime(self.log,(200,200))

    def test_provisional_only(self):
        missing = review(self.d,self.log)
        self.assertIsNone(missing['status'])
        self.assertIsNone(missing['usage'])
        self.assertEqual(service_status(missing),'provider_read_timeout')
        costs = meter(self.root,'qwen',{self.d.name:missing})
        self.assertEqual(costs['tokens'],13+allowance(self.body)['tokens'])
        self.assertEqual(costs['requests'],1)
        self.assertEqual(costs['pending_costs'],1)
        for change in (dict(status=429),dict(usage=0),dict(log=None),dict(error='other')):
            with self.assertRaises(ValueError):
                meter(self.root,'qwen',{self.d.name:dict(missing,**change)})
        with self.assertRaises(ValueError):
            notice(dict(category='provider_rate_limit',refused=missing))
        with self.assertRaises(ValueError):
            notice(dict(category='provider_read_timeout',unanswered=missing,refused=missing))

    def test_wrong_failure_point(self):
        self.write_log('transport.py\nTimeoutError: The read operation timed out')
        with self.assertRaises(ValueError):
            review(self.d,self.log)

    def test_received_response(self):
        save(self.d/'api-02.json',dict(request=self.body,started=20,response={}))
        with self.assertRaises(ValueError):
            review(self.d,self.log)

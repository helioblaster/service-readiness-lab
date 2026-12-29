import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from readiness import Config, simulate, summarize

def event(t, *probes, service="api"):
    return {"service":service,"at_ms":t,"probes":[{"status":s,"latency_ms":l} for s,l in probes]}

class TestReadiness(unittest.TestCase):
    def test_success(self):
        self.assertEqual(simulate([event(0,(200,4))])[0]["result"],"ready")
    def test_retry_success(self):
        row = simulate([event(0,(503,10),(200,5))])[0]
        self.assertEqual((row["result"],row["attempts"],row["elapsed_ms"]),("ready",2,35))
    def test_permanent_no_retry(self):
        row = simulate([event(0,(401,5),(200,5))])[0]
        self.assertEqual((row["attempts"],row["result"]),(1,"http_permanent"))
    def test_429_retries(self):
        self.assertEqual(simulate([event(0,(429,5),(200,5))])[0]["attempts"],2)
    def test_timeout_inclusive(self):
        row=simulate([event(0,(200,100))])[0]
        self.assertEqual((row["result"],row["elapsed_ms"]),("timeout",100))
    def test_cap_retries(self):
        self.assertEqual(simulate([event(0,(503,2),(503,2),(200,2))])[0]["attempts"],2)
    def test_open_blocks(self):
        rows=simulate([event(0,(503,1)),event(5,(503,1)),event(7,(200,1))])
        self.assertEqual((rows[1]["circuit"],rows[2]["result"],rows[2]["attempts"]),("open","blocked",0))
    def test_halfopen_recovery(self):
        rows=simulate([event(0,(503,1)),event(5,(503,1)),event(106,(200,1))])
        self.assertEqual((rows[2]["circuit_before"],rows[2]["circuit"]),("half-open","closed"))
    def test_halfopen_reopen_no_retry(self):
        rows=simulate([event(0,(503,1)),event(5,(503,1)),event(106,(503,1),(200,1)),event(108,(200,1))])
        self.assertEqual((rows[2]["attempts"],rows[2]["circuit"],rows[3]["result"]),(1,"open","blocked"))
    def test_reset_failure_streak(self):
        rows=simulate([event(0,(503,1)),event(5,(200,1)),event(10,(503,1))])
        self.assertEqual(rows[-1]["circuit"],"closed")
    def test_separate_services(self):
        rows=simulate([event(0,(503,1)),event(5,(503,1)),event(7,(200,1),service="db")])
        self.assertEqual(rows[-1]["result"],"ready")
    def test_busy_no_overlap(self):
        rows=simulate([event(0,(200,10)),event(9,(503,1)),event(10,(200,1))])
        self.assertEqual([r["result"] for r in rows],["ready","busy","ready"])
    def test_empty_probe_no_failure(self):
        rows=simulate([event(0),event(5),event(9,(503,1))])
        self.assertEqual(rows[2]["circuit"],"closed")
    def test_out_of_order(self):
        with self.assertRaises(ValueError):
            simulate([event(9),event(1)])
    def test_config_validation(self):
        with self.assertRaises(ValueError):
            Config(timeout_ms=0)
    def test_probe_validation(self):
        with self.assertRaises(ValueError):
            simulate([event(0,(200,-1))])
    def test_metrics(self):
        metrics=summarize(simulate([event(0,(503,1),(200,1)),event(0,(200,1),service="db")]))
        self.assertEqual(metrics["api"]["attempts"],2)
        self.assertEqual(metrics["db"]["results"],{"ready":1})
    def test_real_cli(self):
        out=subprocess.run([sys.executable,"readiness.py","fixtures/scenario.json"],capture_output=True,text=True,check=True)
        data=json.loads(out.stdout)
        self.assertEqual(data["metrics_by_service"]["api"]["checks"],6)
        self.assertEqual(data["trace"][4]["result"],"blocked")
        self.assertEqual(data["trace"][5]["circuit_before"],"half-open")
    def test_invalid_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"invalid.json"
            p.write_text("{}")
            out=subprocess.run([sys.executable,"readiness.py",str(p)],capture_output=True,text=True)
            self.assertEqual(out.returncode,2)
            self.assertIn("invalid fixture",out.stderr)

if __name__=="__main__":
    unittest.main()

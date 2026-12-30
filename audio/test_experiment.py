"""Offline integration checks. All HTTP traffic goes to an in-process loopback server."""
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
from types import SimpleNamespace
import unittest

import protocol as p
import engine
import report

ROW = dict(id="abc", ds="clotho", clip="clip", anchor=1, y=1, votes=[1, 1, 1, 1],
           candidates=["first", "second"], refs=["one", "two", "three", "four", "five"],
           sets=[[0, 1, 2], [0, 3, 4], [1, 2, 3], [0, 1, 2, 3, 4]])


class Offline(unittest.TestCase):
    def test_cells(self):
        jobs = list(p.jobs([ROW]))
        self.assertEqual(len(jobs), 24)
        self.assertEqual(len({j["id"] for j in jobs}), 24)
        self.assertEqual(len(list(p.jobs([ROW], True))), 6)
        for job in jobs:
            prompt = json.loads(p.messages(job)[1]["content"])
            self.assertEqual(set(prompt), {"refs", "A", "B"})
            self.assertEqual(prompt["A"], ROW["candidates"][job["rev"]])
        self.assertEqual(len({(j["slot"], tuple(j["refs"])) for j in jobs}), 10)

    def test_metrics(self):
        answers = {j["id"]: 1 for j in p.jobs([ROW])}
        for c in p.GROUPS["C"]:
            answers["abc-" + c + "-0"] = -1
        s = report.score(ROW, answers)
        self.assertEqual(s["C"]["all_wrong"], .5)
        self.assertEqual(s["C"]["accuracy"], .5)
        self.assertEqual(s["C"]["order_flip"], 1)
        self.assertEqual(s["E"]["all_wrong"], 0)
        self.assertEqual(s["E"]["accuracy"], 1)
        self.assertEqual(report.bootstrap([s], "all", 100)[0]["delta"], -.5)
        self.assertEqual(report.transitions([s], "all")[0]["now_correct"], .5)
        self.assertAlmostEqual(report.fractional_capture([(1, 1), (1, 0), (1, 0)], 1), 1/3)

    def test_parser(self):
        self.assertEqual(engine.parse_answer(" B.\n"), "B")
        for bad in ("A or B", "Answer: A", "", None, ["A"]):
            self.assertIsNone(engine.parse_answer(bad))

    @unittest.skipUnless(all((p.DATA / (ds + "_eval.json")).exists() for ds in p.HASHES),
                         "Run prepare to test pinned data")
    def test_split(self):
        splits, stats = p.prepare_rows(p.load_sources(), include_reserved=True)
        dev, test = splits["pilot"], splits["test"]
        self.assertEqual([len(dev), len(test)], [100, 1291])
        self.assertFalse({r["clip"] for r in dev} & {r["clip"] for r in test})
        self.assertEqual(sum(d["eligible"] for d in stats.values()), 1575)
        self.assertEqual(len({j["id"] for j in p.jobs(dev + test)}), 33384)
        with redirect_stdout(StringIO()):
            counts = report.probe(splits)["all"]
        self.assertEqual((counts["any_flip"], counts["unanimous_flip"], counts["reversals"]),
                         (607, 218, 10908))

    def test_loopback(self):
        received = []

        class Fake(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                received.append(data)
                if self.headers.get("Authorization") != "Bearer dummy":
                    self.send_error(401)
                    return
                if len(received) == 1:
                    self.send_error(429)
                    return
                user = json.loads(data["messages"][1]["content"])
                vote = "A" if user["A"] == "first" else "B"
                if len(received) == 2:
                    vote = "A or B"
                obj = {"model": data["model"], "choices": [{"message": {"content": vote}}],
                       "usage": {"prompt_tokens": 10, "completion_tokens": 1}}
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(obj).encode())

        server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with TemporaryDirectory() as tmp, redirect_stdout(StringIO()):
                folder = Path(tmp)
                url = "http://127.0.0.1:%d/v1/chat/completions" % server.server_port
                cfg = [{"model": "local" + str(i), "endpoint": url, "key_env": "DUMMY_KEY",
                        "params": {"max_tokens": 16}} for i in range(3)]
                path = folder / "example.json"
                path.write_text(json.dumps(cfg), encoding="utf-8")
                self.assertEqual(engine.config(path), cfg)
                jobs = list(p.jobs([ROW], True))
                args = SimpleNamespace(mock=False, workers=1, rpm=30000, timeout=4,
                                       retries=0, max_requests=2)
                db = engine.ledger(folder, cfg, False)
                try:
                    self.assertFalse(engine.collect(db, jobs, cfg, ["dummy"]*3, args))
                    self.assertEqual(len(received), 2)
                    self.assertFalse(engine.completed(db))
                    self.assertEqual([x[0] for x in db.execute("SELECT status FROM calls ORDER BY seq")],
                                     ["retry_429", "invalid"])
                    self.assertFalse(engine.collect(db, jobs, cfg, ["dummy"]*3, args))
                    self.assertEqual(len(engine.completed(db)), 2)
                finally:
                    db.close()
                db = engine.ledger(folder, cfg, False)
                args.max_requests = 6
                try:
                    self.assertTrue(engine.collect(db, jobs, cfg, ["dummy"]*3, args))
                    self.assertTrue(engine.collect(db, jobs, cfg, ["dummy"]*3, args))
                    self.assertEqual(len(received), 8)
                    self.assertEqual(list(engine.completed(db).values()), [1]*6)
                    self.assertEqual(engine.request(jobs[0], cfg[0], "wrong", 4)[0], "fatal_401")
                finally:
                    db.close()
                cfg[0]["model"] = "changed"
                with self.assertRaises(ValueError):
                    engine.ledger(folder, cfg, False)
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    unittest.main()

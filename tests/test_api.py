import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import app  # noqa: E402


class TestTaskAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fd, cls.db_path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        app.TaskHandler.db_path = cls.db_path
        app.get_db(cls.db_path).close()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), app.TaskHandler)
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        os.unlink(cls.db_path)

    def call(self, method, path, body=None, raw=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_health(self):
        status, body = self.call("GET", "/health")
        self.assertEqual((status, body), (200, {"status": "ok"}))

    def test_create_and_get_task(self):
        status, task = self.call("POST", "/tasks",
                                 {"title": "Learn SQL joins", "priority": "high",
                                  "due_date": "2027-01-10"})
        self.assertEqual(status, 201)
        self.assertEqual(task["status"], "todo")  # default
        status, fetched = self.call("GET", f"/tasks/{task['id']}")
        self.assertEqual(status, 200)
        self.assertEqual(fetched["title"], "Learn SQL joins")

    def test_validation_errors(self):
        for payload in [{}, {"title": "  "},
                        {"title": "x", "status": "doing"},
                        {"title": "x", "priority": "urgent"},
                        {"title": "x", "due_date": "10-01-2027"},
                        {"title": "x", "surprise": 1}]:
            status, body = self.call("POST", "/tasks", payload)
            self.assertEqual(status, 400, payload)
            self.assertIn("error", body)
        status, body = self.call("POST", "/tasks", raw=b"not json")
        self.assertEqual(status, 400)

    def test_list_filters(self):
        self.call("POST", "/tasks", {"title": "Filter A", "status": "done", "priority": "low"})
        self.call("POST", "/tasks", {"title": "Filter B", "status": "todo", "priority": "low"})
        status, body = self.call("GET", "/tasks?status=done&priority=low")
        self.assertEqual(status, 200)
        self.assertTrue(all(t["status"] == "done" and t["priority"] == "low"
                            for t in body["tasks"]))
        self.assertGreaterEqual(body["count"], 1)
        status, _ = self.call("GET", "/tasks?status=nope")
        self.assertEqual(status, 400)

    def test_update_patch_and_put(self):
        _, task = self.call("POST", "/tasks", {"title": "Old title"})
        status, updated = self.call("PATCH", f"/tasks/{task['id']}", {"status": "in_progress"})
        self.assertEqual((status, updated["status"], updated["title"]),
                         (200, "in_progress", "Old title"))
        status, updated = self.call("PUT", f"/tasks/{task['id']}",
                                    {"title": "New title", "status": "done"})
        self.assertEqual((status, updated["title"]), (200, "New title"))
        status, _ = self.call("PUT", f"/tasks/{task['id']}", {"status": "done"})  # title required
        self.assertEqual(status, 400)

    def test_delete_and_404s(self):
        _, task = self.call("POST", "/tasks", {"title": "Delete me"})
        status, body = self.call("DELETE", f"/tasks/{task['id']}")
        self.assertEqual((status, body), (200, {"deleted": task["id"]}))
        for method, path in [("GET", f"/tasks/{task['id']}"),
                             ("DELETE", f"/tasks/{task['id']}"),
                             ("GET", "/tasks/999999"),
                             ("GET", "/unknown")]:
            status, body = self.call(method, path)
            self.assertEqual(status, 404, (method, path))
            self.assertIn("error", body)


if __name__ == "__main__":
    unittest.main()

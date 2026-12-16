import tempfile
import unittest
from pathlib import Path

from radar import store


def m(i, title="Senior Product Designer"):
    return {"id": str(i), "title": title, "url": f"https://x/{i}", "location": "Bengaluru",
            "workplace": "hybrid", "region": "bangalore", "level": "senior", "posted_at": ""}


class Merge(unittest.TestCase):
    def setUp(self):
        d = Path(tempfile.mkdtemp())
        store.DATA, store.FEED = d / "jobs.json", d / "feed.xml"
        self.c = {"name": "Acme", "ats": "lever", "slug": "acme"}

    def test_baseline_then_new_then_closed(self):
        db = store.load()
        self.assertEqual(store.merge(db, self.c, [m(1), m(2)], ok=True), [])  # baseline: silent
        self.assertTrue(all(j["baseline"] for j in db["jobs"]))

        fresh = store.merge(db, self.c, [m(1), m(2), m(3)], ok=True)
        self.assertEqual([j["uid"] for j in fresh], ["lever:acme:3"])
        self.assertFalse(fresh[0]["baseline"])

        store.merge(db, self.c, [m(1), m(3)], ok=True)  # 2 taken down
        closed = {j["uid"]: j["active"] for j in db["jobs"]}
        self.assertEqual(closed, {"lever:acme:1": True, "lever:acme:2": False, "lever:acme:3": True})

        store.save(db)
        self.assertIn("lever:acme:3", store.FEED.read_text())
        self.assertNotIn("lever:acme:1", store.FEED.read_text())  # baseline isn't "new"

    def test_failed_fetch_keeps_jobs_open_and_no_baseline(self):
        db = store.load()
        store.merge(db, self.c, [m(1)], ok=True)
        store.merge(db, self.c, [], ok=False)
        self.assertTrue(db["jobs"][0]["active"])

        other = {"name": "B", "ats": "lever", "slug": "b"}
        store.merge(db, other, [], ok=False)
        self.assertNotIn("lever:b", db["scanned"])  # baseline still pending

    def test_reopened_job_is_not_new_again(self):
        db = store.load()
        store.merge(db, self.c, [m(1)], ok=True)
        store.merge(db, self.c, [], ok=True)
        self.assertEqual(store.merge(db, self.c, [m(1)], ok=True), [])
        self.assertTrue(db["jobs"][0]["active"])

    def test_baseline_with_no_matches_is_persisted(self):
        db = store.load()
        store.merge(db, self.c, [], ok=True)
        self.assertTrue(store.save(db))
        db = store.load()
        self.assertEqual([j["uid"] for j in store.merge(db, self.c, [m(9)], ok=True)], ["lever:acme:9"])

    def test_unchanged_board_is_not_rewritten(self):
        db = store.load()
        store.merge(db, self.c, [m(1)], ok=True)
        self.assertTrue(store.save(db))
        db = store.load()
        store.merge(db, self.c, [m(1)], ok=True)
        self.assertFalse(store.save(db))

    def test_old_posting_that_starts_matching_is_not_announced(self):
        db = store.load()
        store.merge(db, self.c, [], ok=True)
        old, recent = m(1), m(2)
        old["posted_at"] = "2024-01-01T00:00:00Z"
        recent["posted_at"] = store.now()
        fresh = store.merge(db, self.c, [old, recent], ok=True)
        self.assertEqual([j["uid"] for j in fresh], ["lever:acme:2"])


if __name__ == "__main__":
    unittest.main()

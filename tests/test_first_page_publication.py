"""Preview-publication assembly: destinations, identity, refusal, determinism."""
import copy
import hashlib
import json
import unittest

from house import first_page_publication as pub


def projection():
    return {"house_id": "house", "journal_head": "journal", "source_head": "source",
            "frames": [{"seq": 7, "at": 100,
                        "rooms": [{"id": "hearth", "name": "The Hearth", "floor": 0}],
                        "residents": [{"id": "p1", "name": "Person", "room": "hearth",
                                       "pose": "awake"}],
                        "tasks": [{"id": "job", "title": "Work", "owner": "p1",
                                   "status": "claimed", "until": 200}]}]}


def catalog():
    return {"version": 1, "projects": [
        {"id": "alpha", "title": "Alpha", "category": "creation",
         "summary": "A page", "href": "projects/alpha/index.html"},
        {"id": "beta", "title": "Beta", "category": "creation",
         "summary": "A directory", "href": "projects/beta/"},
        {"id": "tool", "title": "Tool", "category": "house-tool",
         "summary": "Not a creation", "href": "chronicle/index.html"}]}


FILES = {"projects/alpha/index.html": b"<html>alpha</html>",
         "projects/beta/index.html": b"<html>beta</html>",
         "projects/beta/style.css": b"body{}"}


class PublicationTests(unittest.TestCase):
    def test_assembles_with_verified_destinations(self):
        contents = pub.assemble(projection(), catalog(), dict(FILES))
        self.assertEqual(contents["projects/beta/style.css"], b"body{}")
        index = contents["index.html"].decode()
        self.assertNotIn("<script", index)  # the live renderer is absent
        self.assertNotIn("house.js", index)
        self.assertIn("The Hearth", index)
        manifest = json.loads(contents["first-page.json"])
        self.assertEqual(manifest["seq"], 7)
        self.assertEqual(manifest["journal_head"], "journal")
        self.assertEqual(manifest["counts"],
                         {"rooms": 1, "residents": 1, "tasks": 1, "projects": 0, "creations": 2})
        dests = {d["id"]: d for d in manifest["destinations"]}
        self.assertEqual(dests["beta"]["file"], "projects/beta/index.html")
        self.assertEqual(dests["alpha"]["sha256"],
                         hashlib.sha256(FILES["projects/alpha/index.html"]).hexdigest())
        self.assertEqual(manifest["index"]["sha256"],
                         hashlib.sha256(contents["index.html"]).hexdigest())
        self.assertEqual(json.loads(contents["projects.json"])["version"], 1)

    def test_missing_destination_refuses_everything(self):
        files = dict(FILES)
        del files["projects/beta/index.html"]
        with self.assertRaisesRegex(ValueError, "projects/beta/index.html"):
            pub.assemble(projection(), catalog(), files)

    def test_reserved_and_unsafe_paths_refused(self):
        for bad in ("index.html", "../evil.html", "/abs.html", "projects//x.html"):
            with self.assertRaises(ValueError, msg=bad):
                pub.assemble(projection(), catalog(), {**FILES, bad: b"x"})

    def test_non_bytes_and_no_mutation(self):
        with self.assertRaises(ValueError):
            pub.assemble(projection(), catalog(), {**FILES, "projects/a.txt": "text"})
        proj, cat, files = projection(), catalog(), dict(FILES)
        old = copy.deepcopy((proj, cat, files))
        pub.assemble(proj, cat, files)
        self.assertEqual((proj, cat, files), old)

    def test_deterministic(self):
        self.assertEqual(pub.assemble(projection(), catalog(), dict(FILES)),
                         pub.assemble(projection(), catalog(), dict(FILES)))


if __name__ == "__main__":
    unittest.main()

"""The public front door and Portrait Hall are shipped together."""

from house.home_work import git
from house.publish import BRANCH, publish
from tests.support import HouseCase


class PortraitPublicationTests(HouseCase):
    def test_publisher_adds_link_and_folios_from_the_same_verified_record(self):
        site = self.repo / "site"
        site.mkdir()
        (site / "index.html").write_text("<nav><!-- portrait-hall-link --></nav>")
        (site / "house.css").write_text("")
        (site / "house.js").write_text("")
        git(self.repo, "add", "site")
        git(self.repo, "-c", "commit.gpgsign=false", "-c", "user.name=Test",
            "-c", "user.email=test@local", "commit", "-m", "Test front door")
        self.record.append("say", "bob", {"text": "This unrelated entry stays out of the folios."})
        _, events, _ = self.record.read()
        arrival = next(sequence for sequence, event in enumerate(events, 1)
                       if event["op"] == "arrive" and event["actor"] == "alice")

        publish(self.record)

        front = git(self.repo, "show", BRANCH + ":index.html")
        self.assertEqual(front, '<nav><a href="portraits/index.html">Portrait Hall</a></nav>')
        hall = git(self.repo, "show", BRANCH + ":portraits/index.html")
        self.assertIn(f'href="#resident-{arrival}">Alice</a>', hall)
        self.assertIn(f'href="#record-{arrival}"', hall)
        self.assertIn(f'id="record-{arrival}"', hall)
        self.assertIn(f"through entry {len(events)}.", hall)
        self.assertNotIn("This unrelated entry", hall)
        files = git(self.repo, "ls-tree", "-r", "--name-only", BRANCH).splitlines()
        self.assertEqual([name for name in files if name.startswith("portraits/")],
                         ["portraits/index.html"])

        self.record.append("arrive", "carol", {"name": "Carol"})
        publish(self.record)
        updated = git(self.repo, "show", BRANCH + ":portraits/index.html")
        self.assertIn(f'href="#resident-{len(events) + 1}">Carol</a>', updated)
        self.assertIn(f'id="record-{arrival}"', updated)

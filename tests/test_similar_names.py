"""Whole-word basename grouping and Qt pane integration."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from collections import Counter
from contextlib import ExitStack
from pathlib import Path
import random
import tempfile
import time
import unittest

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QApplication

from triexplorer.core.similar_names import (
    MIN_SIMILARITY, group_similar_names, similarity, shared_word_weight,
    word_counts, word_weight,
)
from triexplorer.ui.explorer import Explorer
from tests.test_explorer import wait_for

app = QApplication.instance() or QApplication([])


class SimilarNamesLogicTests(unittest.TestCase):
    def test_matching_rules_and_boundary(self):
        self.assertEqual(similarity("Acme Beta Alpha.iso", "acme-beta-alpha.zip"), 1.0)
        self.assertEqual(similarity("foo bar.iso", "foo bar zzzz.zip"), 0.6)
        self.assertEqual(similarity("alpha beta gamma.txt", "alpha BETA delta.doc"), 9/14)
        self.assertLess(similarity("alpha beta gamma.txt", "alpha betamax gamma.doc"), 1.0)
        self.assertEqual(similarity("xylophone.pdf", "phone.zip"), 0.0)
        self.assertEqual(similarity("filename.txt", "name.txt"), 0.0)
        self.assertEqual(similarity("a-b_c.txt", "a b c.zip"), 1.0)
        self.assertEqual(similarity("pre alpha beta.txt", "alpha beta.zip"), 9/12)
        self.assertEqual(similarity("image.7z", "IMAGE.zip"), 1.0)
        self.assertEqual(similarity(".doc", ".doc"), 1.0)
        self.assertEqual(similarity("alpha beta gamma", "alpha beta gamma",left_folder=True,right_folder=True), 1.0)
        self.assertEqual(similarity("αlpha βeta.iso", "ΑLPHA ΒETA.zip"), 1.0)
        self.assertEqual(similarity("", ""), 0.0)
        self.assertAlmostEqual(MIN_SIMILARITY, 0.6)
        self.assertEqual(
            similarity("Acronis True Image Build 41810.iso",
                       "Acronis True Image Build 42980.iso"), 0.0)
        self.assertGreaterEqual(
            similarity("Acronis True Image Build 41810.iso",
                       "Acronis True Image Build 41810 multilingual.zip"), 0.60)
        self.assertGreaterEqual(
            similarity("Annual Report 2025 Q1.pdf", "Annual Report 2025 Q2.pdf"), 0.60)

    def test_anchor_membership_blocks_transitive_chain(self):
        items = [(1, "aaa bbb ddd.pdf", False),
                 (2, "bbb ddd eee.txt", False),
                 (0, "aaa bbb ccc.zip", False)]
        groups = group_similar_names(items)
        self.assertEqual(groups, [[0, 1]])
        self.assertEqual(group_similar_names(reversed(items)), groups)

    def test_repeated_words_counted_not_substrings(self):
        self.assertEqual(similarity("alpha alpha beta.iso", "alpha beta beta.zip"), 9/14)
        self.assertEqual(similarity("foofoo.txt", "foo foo.zip"), 0.0)
        with self.assertRaises(ValueError):
            group_similar_names([], threshold=1.1)

    def test_prefix_filter_does_not_lose_qualifying_pairs(self):
        words = ("alpha", "beta", "gamma", "delta", "zeta", "omega", "longer", "2026", "q1")
        rng = random.Random(42)
        names = [(" ".join(rng.choices(words, k=rng.randrange(1, 6))) + ".iso")
                 for _ in range(220)]
        # Compare the optimized leader grouping against a brute-force anchor
        # implementation to detect any false negatives due to prefix filtering.
        items = [(i, name, False) for i, name in enumerate(names)]
        expected = []
        for i, name, _ in sorted(items, key=lambda v:(v[1].casefold(),v[1],v[0])):
            winner = None
            best = -1.0
            for group in expected:
                anchor = names[group[0]]
                score = similarity(name,anchor)
                if score >= 0.6 - 1e-12 and score > best:
                    winner, best = group, score
            if winner is None:
                expected.append([i])
            else:
                winner.append(i)
        expected = [x for x in expected if len(x)>1]
        self.assertEqual(group_similar_names(items), expected)

    def test_large_similar_prefixes_are_not_quadratic(self):
        # No pair reaches 60%, despite a common word in every filename.
        items = [(i, f"File {i:05d}.txt", False) for i in range(5500)]
        start = time.monotonic()
        self.assertEqual(group_similar_names(items), [])
        self.assertLess(time.monotonic()-start, 3.0)


class SimilarNamesPaneTests(unittest.TestCase):
    def test_toggle_grouping_sorting_filter_and_persistence(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as cleanup:
            root = Path(tmp)
            base = root / "folder"
            base.mkdir()
            filenames = (
                "Acronis True Image Build 41810.iso",
                "acronis-true-image-build-41810.zip",
                "ACRONIS True Image Build 41810 Multilingual.iso",
                "annual_report_2025_Q1.pdf",
                "Annual Report 2025 Q2.pdf",
                "NotRelatedThing.xyz",
            )
            for name in filenames:
                (base / name).write_bytes(b"x")
            (base / "Acronis True Image Build 41810 Bootable ISO").mkdir()
            cfg = QSettings(str(root / "config.ini"), QSettings.IniFormat)
            cfg.setValue("location", str(base))
            cfg.setValue("cache/sqlite_path", str(root / "folder-cache.sqlite3"))
            cfg.setValue("watcher/enabled", False)
            cfg.setValue("pane/0/mode", "all")
            cfg.setValue("pane/1/mode", "files")
            w = Explorer(cfg)
            cleanup.callback(lambda: (w.close(), w.pool.waitForDone(5000), app.processEvents()))
            w.show()
            wait_for(lambda: w.current == str(base) and not w.workers)
            view, proxy = w.views[0], w.proxies[0]
            self.assertFalse(w.grouping_buttons[0].isChecked())
            self.assertFalse(w.grouping_buttons[1].isVisible())
            self.assertTrue(view.isColumnHidden(6))
            self.assertEqual(proxy.rowCount(), len(filenames)+1)
            self.assertEqual(w.proxies[1].rowCount(), len(filenames))
            w.grouping_buttons[0].setChecked(True)
            self.assertEqual(cfg.value("pane/0/similar_grouping", False, type=bool), True)
            self.assertEqual(proxy.groups_count, 2)
            self.assertFalse(view.isColumnHidden(6))
            self.assertEqual(w.counts[0].text(), "7 items | 2 groups")
            names = [proxy.index(i, 0).data() for i in range(proxy.rowCount())]
            groups = [proxy.index(i, 6).data() for i in range(proxy.rowCount())]
            self.assertTrue(groups[0].startswith("Group 1"), groups)
            self.assertTrue(groups[1].startswith("↳ 1"), groups)
            self.assertTrue(groups[2].startswith("↳ 1"), groups)
            self.assertTrue(groups[3].startswith("↳ 1"), groups)
            self.assertTrue(groups[4].startswith("Group 2"), groups)
            self.assertTrue(groups[5].startswith("↳ 2"), groups)
            self.assertEqual(groups[6], "")
            self.assertEqual({p for p in names[:4] if "acronis" in p.casefold()}, set(names[:4]))
            self.assertEqual(proxy.index(0, 0).data(Qt.UserRole),
                             str(base / names[0]))
            # A descending header click must not split a group.
            view.sortByColumn(1, Qt.DescendingOrder)
            app.processEvents()
            self.assertTrue(proxy.index(0, 6).data().startswith("Group 1"))
            self.assertTrue(proxy.index(4, 6).data().startswith("Group 2"))
            w.search.setText("annual")
            app.processEvents()
            self.assertEqual(proxy.rowCount(), 2)
            self.assertEqual(proxy.groups_count, 1)
            self.assertTrue(proxy.index(0, 6).data().startswith("Group 1"))
            self.assertTrue(w.views[0].isColumnHidden(4))
            self.assertFalse(w.views[0].isColumnHidden(5))
            self.assertEqual(w.proxies[1].rowCount(), 2)
            w.search.clear()
            w.grouping_buttons[0].setChecked(False)
            self.assertEqual(proxy.groups_count, 0)
            self.assertTrue(view.isColumnHidden(6))
            self.assertEqual(cfg.value("pane/0/similar_grouping",True,type=bool),False)
            w.mode_selectors[0].setCurrentIndex(w.mode_selectors[0].findData("files"))
            self.assertFalse(w.grouping_buttons[0].isVisible())
            w.grouping_buttons[0].setChecked(True)
            self.assertTrue(view.isColumnHidden(6))
            w.mode_selectors[0].setCurrentIndex(w.mode_selectors[0].findData("all"))
            self.assertFalse(view.isColumnHidden(6))
            self.assertEqual(proxy.groups_count, 2)

    def test_initial_enabled_grouping_moves_interleaved_singletons(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as cleanup:
            root = Path(tmp)
            base = root / "folder"
            base.mkdir()
            filenames = [
                "Acronis True Image Build 41810.iso",
                "Acronis True Image Build 41810.zip",
                "Acronis True Image Build 42980.iso",
                "Annual Report 2025 Q1.pdf",
                "Annual Report 2025 Q2.pdf",
            ]
            for name in filenames:
                (base / name).touch()
            cfg = QSettings(str(root / "settings.ini"), QSettings.IniFormat)
            cfg.setValue("location", str(base))
            cfg.setValue("cache/sqlite_path", str(root / "cache.sqlite3"))
            cfg.setValue("watcher/enabled", False)
            cfg.setValue("pane/0/mode", "all")
            cfg.setValue("pane/0/similar_grouping", True)
            w = Explorer(cfg)
            cleanup.callback(lambda: (w.close(), w.pool.waitForDone(5000), app.processEvents()))
            w.show()
            wait_for(lambda: w.current == str(base) and not w.workers)
            # The 42980 singleton sorts alphabetically between the two
            # clusters; grouping must move it after both clusters.
            visible = [w.proxies[0].index(i, 0).data()
                       for i in range(w.proxies[0].rowCount())]
            self.assertEqual(
                visible,
                [filenames[0], filenames[1], filenames[3], filenames[4], filenames[2]])
            self.assertEqual(w.proxies[0].groups_count, 2)

    def test_refresh_rebuilds_group_membership(self):
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as cleanup:
            root = Path(tmp)
            base = root / "folder"
            base.mkdir()
            (base / "Example Long Report 2026 One.txt").touch()
            cfg = QSettings(str(root / "config.ini"), QSettings.IniFormat)
            cfg.setValue("location", str(base))
            cfg.setValue("watcher/enabled", False)
            cfg.setValue("cache/sqlite_path", str(root / "cache.sqlite3"))
            cfg.setValue("pane/0/mode", "all")
            cfg.setValue("pane/0/similar_grouping", True)
            w = Explorer(cfg)
            cleanup.callback(lambda: (w.close(), w.pool.waitForDone(5000), app.processEvents()))
            w.show()
            wait_for(lambda: w.current == str(base) and not w.workers)
            self.assertEqual(w.proxies[0].groups_count,0)
            (base / "example long report 2026 Two.txt").touch()
            w.refresh()
            wait_for(lambda: w.proxies[0].rowCount()==2 and w.proxies[0].groups_count==1)
            (base / "example long report 2026 Two.txt").unlink()
            w.refresh()
            wait_for(lambda: w.proxies[0].rowCount()==1 and w.proxies[0].groups_count==0)


if __name__ == "__main__":
    unittest.main()

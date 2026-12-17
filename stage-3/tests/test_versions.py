"""Version grammar and order per ecosystem (stage 2 "Versions", rulings Q1, Q3).
In-process: run inside the image, like test_internal (see RUN.md)."""
import unittest

from app.versions import Invalid, parse

OLDER = {
    "plain": [("1.9.0", "1.10.0"), ("0.0.9", "0.1.0")],
    "wren": [("1.0.0-alpha", "1.0.0-alpha.1"), ("1.0.0-alpha.beta", "1.0.0-alpha.1"),
             ("1.0.0-beta.2", "1.0.0-beta.11"), ("1.0.0-rc.1", "1.0.0"),
             ("1.0.0-alpha", "1.0.0-1"), ("1.0.0-rc", "1.0.0-rc.1"), ("1.0.0-A", "1.0.0-a"),
             ("1.9.9", "1.10.0-rc.1")],
    "heron": [("2.0.dev0", "2.0a1"), ("2.0a1", "2.0b1"), ("2.0b1", "2.0rc1"),
              ("2.0rc1", "2.0"), ("2.0", "2.0.post1"), ("2.0rc1", "2.0rc2"),
              ("1.9", "1!0.1"), ("2.0", "2.0.1"), ("2.0.post9", "2.0.1")],
    "crane": [("1.0~rc1", "1.0"), ("1.0", "1.0a"), ("1.0a", "1.0."), ("1.0.", "1.0+"),
              ("1.2", "1.10"), ("1.2-1", "1.2-2"), ("0:9.9", "1:0.1"), ("1.0~~", "1.0~"),
              ("1.0", "1.0.1"), ("2:0.9~rc1-1", "2:0.9-1"), ("1.2-a", "1.2-b")],
}
SAME = {
    "wren": [("1.0.0+a", "1.0.0+b"), ("1.0.0-rc.1+x", "1.0.0-rc.1")],
    "heron": [("2.0", "2.0.0"), ("1", "1.0.0.0.0"), ("0!1.0", "1.0")],
    "crane": [("1.2", "1.2-0"), ("1.2", "0:1.2"), ("1.02", "1.2"),
              ("1.10+dfsg.1", "1.10+dfsg.01")],
}
BAD = {
    "plain": ["1.0", "01.0.0", "1.0.0-rc", "1.0.0 "],
    "wren": ["1.0.0-01", "1.0.0-", "1.0.0+", "1.0", "1.0.0-rc..1"],
    "heron": ["2.0.rc1", "2.0post3", "2.0RC1", "01.0", "1.2.3.4.5.6", "2.0rc", "2.0a1.post1",
              "01!1.0"],
    "crane": ["a1.0", "1.0-1-1", "01:1.0", "1.0-", "1234567890.1", "1.0_1", ""],
}
GOOD = {
    "wren": ["1.0.0-x-y.0+001", "1.0.0-0A"],
    "heron": ["1!2.0.post0", "3.1.dev0"],
    "crane": ["1.0-~1", "0001.2", "1.10+dfsg.1"],
}


class VersionTests(unittest.TestCase):
    def test_order(self):
        for eco, pairs in OLDER.items():
            for a, b in pairs:
                self.assertLess(parse(eco, a), parse(eco, b), (eco, a, b))

    def test_same_version(self):
        for eco, pairs in SAME.items():
            for a, b in pairs:
                self.assertEqual(parse(eco, a), parse(eco, b), (eco, a, b))

    def test_grammar(self):
        for eco, texts in BAD.items():
            for t in texts:
                with self.assertRaises(Invalid, msg=(eco, t)):
                    parse(eco, t)
        for eco, texts in GOOD.items():
            for t in texts:
                parse(eco, t)

    def test_length_limit(self):
        with self.assertRaises(Invalid):
            parse("crane", "1." + "1" * 63)
        parse("crane", "1." + "1" * 9 + "." * 53)


if __name__ == "__main__":
    unittest.main()

"""Tests for glossary_check.py (Lab C.1)."""
from __future__ import annotations

import copy
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import glossary_check as gc  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURE = os.path.join(HERE, "glossary.json")


def entry(term: str = "Alpha", **changes: object) -> dict:
    """Return a clean fictional entry with optional changes."""
    base = {"term": term, "expansion": None,
            "definition": "A fictional idea used in tests.",
            "see": [], "chapters": ["V3C1"], "sources": ["key_one"]}
    base.update(changes)
    return base


def glossary(*entries: dict, **changes: object) -> dict:
    """Return a clean fictional glossary holding the given entries."""
    base = {"title": "Test glossary (fictional)", "max_words": 12,
            "volumes": {"1": {"chapters": 7, "appendices": "ABC"},
                        "3": {"chapters": 8, "appendices": "ABC"}},
            "known_keys": ["key_one", "key_two"], "allow": ["ICT"],
            "entries": list(entries) or [entry()]}
    base.update(changes)
    return base


class Runner(unittest.TestCase):
    """Helpers that write a file and run the checker on it."""

    def run_on(self, data: object) -> tuple[int, str, str]:
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "g.json")
            with open(path, "w", encoding="utf-8") as handle:
                if isinstance(data, str):
                    handle.write(data)
                else:
                    json.dump(data, handle)
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = gc.main(["glossary_check.py", path])
        return code, out.getvalue(), err.getvalue()

    def tags(self, data: dict) -> list[str]:
        code, out, _ = self.run_on(data)
        found = [line.split("]")[0].lstrip(" [")
                 for line in out.splitlines()
                 if line.startswith("      [")]
        self.assertEqual(code, 1 if found else 0)
        return found


class TestFixture(Runner):

    def test_sample_findings(self) -> None:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = gc.main(["glossary_check.py", FIXTURE])
        self.assertEqual(code, 1)
        text = out.getvalue()
        for tag in gc.FINDING_TAGS:
            self.assertEqual(text.count(f"[{tag}]"), 1, tag)
        self.assertIn("Summary: 15 terms, 11 with findings; 11 findings.",
                      text)
        self.assertIn("[  5] BGD e-GOV CIRT", text)
        self.assertIn("[ORDER] should come before 'CSA'.", text)
        self.assertIn("[TOO-LONG] 40 words; the limit is 35.", text)
        self.assertNotIn("[  1]", text)
        self.assertTrue(all(len(line) <= 78 for line in text.splitlines()))

    def test_fixture_fixed_is_clean(self) -> None:
        with open(FIXTURE, encoding="utf-8") as handle:
            data = json.load(handle)
        fixed = copy.deepcopy(data)
        rows = fixed["entries"]
        rows[1]["see"] = []
        rows[3]["sources"] = ["bd_csa_2026"]
        rows.insert(0, rows.pop(4))
        rows[6]["chapters"] = ["V3C5"]
        rows[7]["chapters"] = ["V3C2"]
        rows[8]["expansion"] = "National ICT and Cyber Security Rating " \
                               "System"
        rows[9]["see"] = []
        rows[11]["definition"] = "A team that monitors systems and " \
                                 "handles security alerts."
        rows[12]["definition"] = " ".join(
            rows[12]["definition"].split()[:16]) + "."
        del rows[13]
        rows[13]["definition"] = "Entry without the permission of a " \
                                 "person entitled to give it (s.2(ফ))."
        self.assertEqual(self.tags(fixed), [])
        _, out, _ = self.run_on(fixed)
        self.assertIn("Summary: 14 terms. Findings: none.", out)


class TestFindings(Runner):

    def test_clean(self) -> None:
        self.assertEqual(self.tags(glossary()), [])

    def test_order_ignores_case_and_punctuation(self) -> None:
        ok = glossary(entry("e-KYC", expansion="electronic know your "
                            "customer"), entry("Ekyd"), entry("EL"))
        self.assertNotIn("ORDER", self.tags(ok))
        bad = glossary(entry("Beta"), entry("alpha"))
        self.assertEqual(self.tags(bad), ["ORDER"])
        _, out, _ = self.run_on(bad)
        self.assertIn("[  2] alpha", out)

    def test_order_neighbour_only(self) -> None:
        data = glossary(entry("Beta"), entry("Alpha"), entry("Gamma"))
        self.assertEqual(self.tags(data), ["ORDER"])

    def test_duplicate(self) -> None:
        data = glossary(entry("Safe harbour"), entry("Safe-harbour"))
        self.assertEqual(self.tags(data), ["DUPLICATE"])
        data = glossary(entry("Safe harbour"), entry("Zeta"),
                        entry("safe harbour"))
        self.assertIn("DUPLICATE", self.tags(data))

    def test_circular(self) -> None:
        for definition in ("Alpha is old.", "An alpha thing.",
                           "Old (alpha)."):
            data = glossary(entry(definition=definition))
            self.assertEqual(self.tags(data), ["CIRCULAR"], definition)
        for definition in ("Alphabet soup.", "Pre-alphas only."):
            data = glossary(entry(definition=definition))
            self.assertNotIn("CIRCULAR", self.tags(data), definition)

    def test_too_long(self) -> None:
        twelve = " ".join(["word"] * 12)
        self.assertEqual(self.tags(glossary(entry(definition=twelve))), [])
        data = glossary(entry(definition=twelve + " more"))
        self.assertEqual(self.tags(data), ["TOO-LONG"])
        _, out, _ = self.run_on(data)
        self.assertIn("13 words; the limit is 12.", out)

    def test_see(self) -> None:
        good = glossary(entry("Alpha", see=["beta"]), entry("Beta"))
        self.assertEqual(self.tags(good), [])
        self.assertEqual(self.tags(glossary(entry(see=["Gamma"]))),
                         ["UNKNOWN-SEE"])
        self.assertEqual(self.tags(glossary(entry(see=["alpha"]))),
                         ["SELF-SEE"])
        long_target = "A see-also target long enough to need wrapping"
        _, out, _ = self.run_on(glossary(entry(see=[long_target])))
        self.assertIn("wrapping' is\n          not a term.", out)
        self.assertTrue(all(len(line) <= 78 for line in out.splitlines()))

    def test_undefined(self) -> None:
        data = glossary(entry(definition="Kept by the NCSA."))
        self.assertEqual(self.tags(data), ["UNDEFINED"])
        data = glossary(entry(expansion="Old NCSA name"))
        self.assertEqual(self.tags(data), ["UNDEFINED"])
        data = glossary(entry(definition="Kept by the NCSA and NCSA."))
        self.assertEqual(self.tags(data), ["UNDEFINED"])
        defined = glossary(
            entry("Alpha", definition="Kept by the NCSA and two CIRTs, "
                  "under ICT rules, per SY0-701 and BGD notes."),
            entry("BGD e-GOV CIRT"),
            entry("NCSA", expansion="National Cyber Security Agency"),
            entry("SY0-701", expansion="exam code"), max_words=30)
        self.assertEqual(self.tags(defined), [])

    def test_tokens(self) -> None:
        self.assertEqual(gc.undefined("See e-GOV, s.2(ক), Common Criteria, "
                                      "Ab and IV.4.c.", set()), ["IV"])
        self.assertEqual(gc.undefined("ISO/IEC 17025 and BB's rule",
                                      set()), ["ISO", "IEC", "BB"])
        self.assertEqual(gc.undefined("SOCs", {"SOC"}), [])
        self.assertEqual(gc.undefined("SY0-701 ok", set()), ["SY0-701"])

    def test_expansion(self) -> None:
        for term in ("NCSA", "e-KYC", "DevSecOps", "SY0-701"):
            data = glossary(entry(term))
            self.assertEqual(self.tags(data), ["NO-EXPANSION"], term)
        for term in ("Agency", "BGD e-GOV CIRT", "Cyber Tribunal"):
            data = glossary(entry(term))
            self.assertEqual(self.tags(data), [], term)
        self.assertTrue(gc.is_acronym("e-KYC"))
        self.assertFalse(gc.is_acronym("BGD e-GOV CIRT"))

    def test_chapters_and_keys(self) -> None:
        self.assertEqual(self.tags(glossary(entry(chapters=[]))),
                         ["NO-CHAPTER"])
        for chapter in ("V3C9", "V3C0", "V2C1", "V3D", "V3", "v3c1"):
            data = glossary(entry(chapters=[chapter]))
            self.assertEqual(self.tags(data), ["UNKNOWN-CHAPTER"], chapter)
        for chapter in ("V3C8", "V1C7", "V1A", "V3C"):
            self.assertEqual(self.tags(glossary(entry(chapters=[chapter]))),
                             [], chapter)
        self.assertEqual(self.tags(glossary(entry(sources=["key_three"]))),
                         ["UNKNOWN-KEY"])
        self.assertEqual(self.tags(glossary(entry(sources=[]))), [])

    def test_singular_summary(self) -> None:
        _, out, _ = self.run_on(glossary(entry(chapters=[])))
        self.assertIn("Summary: 1 terms, 1 with findings; 1 finding.", out)


class TestInputErrors(Runner):

    def assert_error(self, data: object, text: str) -> None:
        code, out, err = self.run_on(data)
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn(text, err)

    def test_file_errors(self) -> None:
        self.assert_error("{not json", "bad JSON")
        self.assert_error([], "must hold a JSON object")
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = gc.main(["glossary_check.py"])
        self.assertEqual(code, 2)
        self.assertIn("usage:", err.getvalue())
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = gc.main(["x", os.path.join(HERE, "no-such.json")])
        self.assertEqual(code, 2)
        self.assertIn("cannot read", err.getvalue())

    def test_top_level(self) -> None:
        self.assert_error(glossary(extra=1), "unknown key 'extra'")
        data = glossary()
        del data["allow"]
        self.assert_error(data, "missing key 'allow'")
        self.assert_error(glossary(title="x" * 61), "longer than 60")
        for words in (9, 121, True, 20.5):
            self.assert_error(glossary(max_words=words), "'max_words'")
        self.assert_error(glossary(known_keys=["Bad-Key"]),
                          "not a citation key")
        self.assert_error(glossary(allow=["ict"]), "not an acronym")
        self.assert_error(glossary(entries=[]), "1 to 400 entries")
        self.assert_error(glossary(entries=[entry()] * 401),
                          "1 to 400 entries")

    def test_volumes(self) -> None:
        for volumes, text in (
                ({}, "non-empty"),
                ({"0": {"chapters": 1, "appendices": ""}}, "bad volume"),
                ({"1": {"chapters": 1}}, "needs 'chapters'"),
                ({"1": {"chapters": 1, "appendices": "", "x": 1}},
                 "needs 'chapters'"),
                ({"1": {"chapters": 0, "appendices": ""}}, "1 to 20"),
                ({"1": {"chapters": 21, "appendices": ""}}, "1 to 20"),
                ({"1": {"chapters": True, "appendices": ""}}, "1 to 20"),
                ({"1": {"chapters": 2, "appendices": "ab"}}, "capitals")):
            self.assert_error(glossary(volumes=volumes), text)

    def test_entries(self) -> None:
        self.assert_error(glossary(entries=["x"]), "must be an object")
        self.assert_error(glossary(entry(colour="red")),
                          "unknown key 'colour'")
        bad = entry()
        del bad["see"]
        self.assert_error(glossary(bad), "missing key 'see'")
        self.assert_error(glossary(entry("t" * 41)), "longer than 40")
        self.assert_error(glossary(entry(" Alpha")), "stray spaces")
        self.assert_error(glossary(entry("Safe  harbour")), "stray spaces")
        self.assert_error(glossary(entry(expansion="")), "'expansion'")
        self.assert_error(glossary(entry(expansion="e" * 101)),
                          "longer than 100")
        self.assert_error(glossary(entry(definition="d" * 1001)),
                          "longer than 1000")
        self.assert_error(glossary(entry(see="Beta")), "'see'")
        self.assert_error(glossary(entry(chapters=[3])), "'chapters'")
        self.assert_error(glossary(entry(sources=None)), "'sources'")


if __name__ == "__main__":
    unittest.main()

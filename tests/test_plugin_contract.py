import unittest
from unittest.mock import Mock, patch

from archspec.core import SpecError
from archspec.plugins import BUILTINS, load, render


class PluginContractTests(unittest.TestCase):
    def test_builtin_registry(self):
        self.assertEqual(len(BUILTINS), 14)
        for name in BUILTINS:
            with self.subTest(name=name):
                self.assertTrue(callable(load(name)))

    def test_external_plugin_discovery(self):
        generator = Mock()
        entry = Mock()
        entry.name = "external"
        entry.load.return_value = generator
        with patch("archspec.plugins.entry_points", return_value=[entry]) as discover:
            self.assertIs(load("external"), generator)
            discover.assert_called_once_with(group="archspec.plugins")

    def test_unknown_or_ambiguous_plugin(self):
        entry = Mock()
        entry.name = "external"
        for entries in ([], [entry, entry]):
            with self.subTest(count=len(entries)):
                with patch("archspec.plugins.entry_points", return_value=entries):
                    with self.assertRaisesRegex(SpecError, "^unknown or ambiguous plugin: external$"):
                        load("external")

    def test_plugin_receives_isolated_inputs(self):
        model, config = {"items": []}, {"options": []}
        def generate(m, c):
            m["items"].append(1)
            c["options"].append(2)
            return {"nested/report.txt": "ok"}

        with patch("archspec.plugins.load", return_value=generate):
            self.assertEqual(render("example", model, config), {"nested/report.txt": "ok"})
        self.assertEqual(model, {"items": []})
        self.assertEqual(config, {"options": []})

    def test_plugin_output_contract(self):
        invalid = [None, [], {"": ""}, {1: ""}, {"/absolute": ""}, {"a//b": ""},
                   {"a/./b": ""}, {"a/../b": ""}, {"a\\b": ""}, {"a:b": ""},
                   {"valid.txt": b"not text"}]
        for output in invalid:
            with self.subTest(output=output):
                with patch("archspec.plugins.load", return_value=lambda *_: output):
                    with self.assertRaises(SpecError):
                        render("example", {}, {})


if __name__ == "__main__":
    unittest.main()

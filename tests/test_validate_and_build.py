import json
import pathlib
import unittest


ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestRepoBootstrap(unittest.TestCase):
    def test_manifest_exists_and_valid_json(self):
        manifest_path = ROOT / "packaging" / "manifest.json"
        self.assertTrue(manifest_path.is_file())
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(data["skill_name"], "paper-deep-read")


if __name__ == "__main__":
    unittest.main()

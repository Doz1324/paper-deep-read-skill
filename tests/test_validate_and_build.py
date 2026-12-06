import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile


ROOT = Path(__file__).resolve().parent.parent
VALIDATOR = ROOT / "tools" / "validate_skill.py"
BUILDER = ROOT / "tools" / "build_package.py"
MANIFEST = ROOT / "packaging" / "manifest.json"
TOKEN = "SECRET_LAB_" + "TOKEN_XYZ"
TABLE = "| 名称 | 一句话 | 在我的实验里 | 易混淆 | 掌握 |\n| --- | --- | --- | --- | --- |"
MIT_TEXT = "MIT License\n\nCopyright (c) 2026 test\n\nPermission is hereby granted, free of charge.\n"


class TestRepoBootstrap(unittest.TestCase):
    def test_manifest_exists_and_valid_json(self):
        self.assertTrue(MANIFEST.is_file())
        data = json.loads(MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(data["skill_name"], "paper-deep-read")
        self.assertIn("LICENSE", data["required_files"])


class TestValidateAndBuild(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)
        self.root = self.temp / "repo"
        self.manifest = self.root / "packaging" / "manifest.json"
        self.config = json.loads(MANIFEST.read_text(encoding="utf-8"))
        self.config["required_files"] = ["LICENSE", "SKILL.md", "references/note.md"]
        self.manifest.parent.mkdir(parents=True)
        self.save_manifest()
        (self.root / "LICENSE").write_text(MIT_TEXT, encoding="utf-8")
        self.source = self.root / self.config["source_dir"]
        (self.source / "references").mkdir(parents=True)
        (self.source / "LICENSE").write_text(MIT_TEXT, encoding="utf-8")
        self.note = self.source / "references" / "note.md"
        self.note.write_text("示例资料\n", encoding="utf-8")
        self.skill = self.source / "SKILL.md"
        self.set_skill()
        self.listing = self.root / self.config["listing_doc"]
        self.listing.parent.mkdir()
        self.copy = "## 一、展示文案\n逐单元带读\n## 二、上架前核对清单\n反例：最好、全网首发\n"
        self.listing.write_text(self.copy, encoding="utf-8")
        self.words = self.temp / "blocklist.txt"
        self.words.write_text(f"  # 示例资料\n\n  {TOKEN.lower()}  \n", encoding="utf-8")
        self.output = self.root / self.config["output_zip"]

    def save_manifest(self):
        self.manifest.write_text(json.dumps(self.config), encoding="utf-8")

    def set_skill(self, *, name="paper-deep-read", desc="逐单元带读，解释元素。", extra="", body=TABLE):
        self.skill.write_text(f"---\nname: {name}\ndescription: {desc}\n{extra}---\n{body}\n", encoding="utf-8")

    def cli(self, script, *args, error=None, manifest=None):
        cmd = [sys.executable, "-B", script, "--manifest", manifest or self.manifest, *args]
        result = subprocess.run(cmd, cwd=self.temp, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                encoding="utf-8")
        self.assertEqual(result.returncode, 0 if error is None else 1, result.stdout)
        self.assertIn("PASS" if error is None else "FAIL", result.stdout)
        if error is not None:
            self.assertIn(error, result.stdout)
        return result.stdout

    def validate(self, target, *args, **kwargs):
        return self.cli(VALIDATOR, "--target", target, *args, **kwargs)

    def make_zip(self, extra=(), include_defaults=True):
        self.output.parent.mkdir(exist_ok=True)
        with zipfile.ZipFile(self.output, "w", zipfile.ZIP_DEFLATED) as archive:
            if include_defaults:
                archive.writestr("paper-deep-read/LICENSE", (self.source / "LICENSE").read_bytes())
                archive.writestr("paper-deep-read/SKILL.md", self.skill.read_bytes())
                archive.writestr("paper-deep-read/references/note.md", self.note.read_bytes())
            for name, data in extra:
                archive.writestr(name, data)

    def init_git_repo(self, user_name="Test Author", user_email="author@example.com"):
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.root)], check=True)
        subprocess.run(["git", "-C", str(self.root), "config", "--local", "user.name", user_name], check=True)
        subprocess.run(["git", "-C", str(self.root), "config", "--local", "user.email", user_email], check=True)

    def test_real_skill_and_listing(self):
        for target in ("skill", "listing"):
            with self.subTest(target=target):
                self.validate(target, "--allow-no-blocklist", manifest=MANIFEST)

    def test_real_build_is_deterministic_and_matches_manifest(self):
        config = json.loads(MANIFEST.read_text(encoding="utf-8"))
        source = ROOT / config["source_dir"]
        output = self.temp / "out" / "package.zip"
        words = self.temp / "real-blocklist.txt"
        sentinel = "UNMATCHED_TEST_" + "GUARD_8848"
        words.write_text(f"{sentinel}\n", encoding="utf-8")
        args = ("--output", output, "--blocklist", words)
        self.cli(BUILDER, *args, manifest=MANIFEST)
        first = output.read_bytes()
        with zipfile.ZipFile(output) as archive:
            expected = sorted(config["required_files"])
            self.assertEqual(archive.namelist(), [f"{config['skill_name']}/{name}" for name in expected])
            for name in expected:
                self.assertEqual(archive.read(f"{config['skill_name']}/{name}"), (source / name).read_bytes())
            self.assertEqual(len({item.date_time for item in archive.infolist()}), 1)
        self.assertLessEqual(len(first), config["max_zip_bytes"])
        self.cli(BUILDER, *args, manifest=MANIFEST)
        self.assertEqual(output.read_bytes(), first)
        self.validate("all", "--zip", output, "--blocklist", words, manifest=MANIFEST)

    def test_build_default_path_and_ignores_source_timestamps(self):
        self.cli(BUILDER, "--allow-no-blocklist")
        first = self.output.read_bytes()
        os.utime(self.note, (946684800, 946684800))
        self.cli(BUILDER, "--allow-no-blocklist")
        self.assertEqual(self.output.read_bytes(), first)
        self.cli(VALIDATOR, "--allow-no-blocklist")

    def test_required_and_non_empty_blocklist(self):
        self.make_zip()
        for target in ("repo", "zip", "all"):
            with self.subTest(target=target):
                self.validate(target, error="--blocklist")
        self.output.unlink()
        self.cli(BUILDER, error="--blocklist")
        self.assertFalse(self.output.exists())
        self.validate("repo", "--allow-no-blocklist", "--blocklist", self.temp / "missing", error="missing")
        empty_words = self.temp / "empty-blocklist.txt"
        empty_words.write_text("# only comments\n\n   \n", encoding="utf-8")
        self.validate("repo", "--blocklist", empty_words, error="不能为空")
        self.cli(BUILDER, "--blocklist", empty_words, error="不能为空")

    def test_required_files_whitelist_depth_and_license(self):
        deep = self.note.parent / "sub" / "deep.md"
        deep.parent.mkdir()
        deep.touch()
        self.note.unlink()
        result = self.validate("skill", error="references/sub/deep.md")
        self.assertIn("缺少包内必需文件 references/note.md", result)
        self.cli(BUILDER, "--allow-no-blocklist", error="references/sub/deep.md")
        self.assertFalse(self.output.exists())

    def test_private_attachment_or_unlisted_file_rejected(self):
        nested = self.source / "notes.zip"
        with zipfile.ZipFile(nested, "w") as zf:
            zf.writestr("secret.txt", TOKEN)
        self.validate("skill", error="notes.zip")
        self.cli(BUILDER, "--blocklist", self.words, error="notes.zip")
        self.assertFalse(self.output.exists())
        nested.unlink()

        extra_md = self.source / "unlisted.md"
        extra_md.write_text("extra\n", encoding="utf-8")
        self.validate("skill", error="白名单")

    def test_license_missing_or_mismatch_rejected(self):
        (self.source / "LICENSE").write_text("Different license text\n", encoding="utf-8")
        self.validate("skill", error="MIT")
        (self.source / "LICENSE").unlink()
        self.validate("skill", error="缺少包内必需文件 LICENSE")

    def test_name_and_frontmatter_keys(self):
        for name in ("UPPER", "double--hyphen", "-leading", "x" * 65, "123"):
            with self.subTest(name=name):
                self.source = self.source.rename(self.source.with_name(name))
                self.skill = self.source / "SKILL.md"
                self.config.update(skill_name=name, source_dir=f"skill/{name}")
                self.save_manifest()
                self.set_skill(name=name)
                self.validate("skill", error="FAIL")
        self.config.update(skill_name="paper-deep-read", source_dir="skill/paper-deep-read")
        self.save_manifest()
        self.source = self.source.rename(self.source.with_name(self.config["skill_name"]))
        self.skill = self.source / "SKILL.md"
        self.set_skill(extra="pricing: custom\n")
        self.validate("skill", error="未知顶层字段 pricing")
        self.set_skill(extra="name: paper-deep-read\n")
        self.validate("skill", error="键重复")
        self.set_skill()
        self.source.rename(self.source.with_name("other-dir"))
        self.config["source_dir"] = "skill/other-dir"
        self.save_manifest()
        self.validate("skill", error="目录名")

    def test_metadata_scalars_and_block_styles(self):
        extra = ("metadata:\n  version: '1'\n  \"display name\": 'it''s #1'\n"
                 "  example: |\n    line: one\n    # literal line\n"
                 "  tags: \"a, b\" # comment\nallowed-tools: Read\n")
        self.set_skill(name='"paper-deep-read"', desc=">-\n  逐单元带读，\n  解释元素。", extra=extra)
        self.validate("skill")
        self.set_skill(desc="|\n  元素\n  收费")
        self.validate("skill", error="收费")
        self.set_skill(desc=r'"\u6536\u8D39"')
        self.validate("skill", error="收费")
        self.set_skill(desc=">-\n  " + "文" * 512 + "\n  " + "文" * 511)
        self.validate("skill")
        self.set_skill(desc="|\n  " + "文" * 1024)
        self.validate("skill", error="1024")

    def test_invalid_metadata(self):
        for raw in ("text", "[]", "\n  - item", "\n  nested:\n    sub: text",
                    "\n  nested: [one, two]", "\n  v: 1", "\n  flag: true", "\n  123: value"):
            with self.subTest(raw=raw):
                self.set_skill(extra=f"metadata: {raw}\n")
                self.validate("skill", error="FAIL")

    def test_description_price_marketing_and_valid_scientific_words(self):
        self.set_skill(desc="逐单元带读，解释元素与单元结构。")
        self.validate("skill")
        for term in ("9.9元", "九元", "十 元", "元/次", "元/月", "元/年", "元/周", "元买断", "¥",
                     "人民币", "美元", "rmb", "Usd", "CNY", "订阅", "支付宝", "微信支付", "SkillPay",
                     "付费技能", "收费", "第一", "最好", "最强", "最优", "免费", "促销", "全网首发", "9块9"):
            with self.subTest(term=term):
                self.set_skill(desc=f"论文带读 {term}")
                self.validate("skill", error="description 包含禁词")

    def test_required_description_and_length(self):
        for desc in ("'   '", "文" * 1025, "null"):
            with self.subTest(desc=desc):
                self.set_skill(desc=desc)
                self.validate("skill", error="FAIL")
        self.skill.write_text("---\nname: paper-deep-read\n---\n" + TABLE, encoding="utf-8")
        self.validate("skill", error="description")

    def test_relative_links(self):
        special = self.note.with_name("note (2).md")
        special.touch()
        self.config["required_files"].append("references/note (2).md")
        self.save_manifest()
        self.set_skill(body=TABLE + '\n[x](references/note.md#part "标题") [y](<./references/note (2).md>)'
                       '\n[x](references/note%20(2).md) [z](#part) [web](https://example.invalid)'
                       '\n[email](mailto:unit@example.invalid) `[示例](missing.md)`')
        self.validate("skill")
        for target in ("missing.md", "../elsewhere.md", "%2e%2e/elsewhere.md"):
            with self.subTest(target=target):
                self.set_skill(body=TABLE + f"\n```md\n[example](ignored.md)\n````\n[x [y [z]]]({target})")
                self.validate("skill", error=target)
        self.note.unlink()
        self.note.symlink_to(self.listing)
        self.set_skill(body=TABLE + "\n[x](./references/note.md)")
        self.validate("skill", error="链接超出技能目录")

    def test_system_files_and_scripts(self):
        for name in (".DS_Store", "._note.md", "__MACOSX", "run.py", "run.sh", "run.JS", "run.ts",
                     "run.exe", "run.bat", "bundle.zip"):
            with self.subTest(name=name):
                path = self.note.parent / name
                path.touch()
                self.validate("skill", error=name)
                path.unlink()

    def test_table_contract(self):
        for bad in (TABLE.replace("易混淆 | 掌握", "掌握 | 易混淆"), TABLE.replace("--- |", "-- |", 1)):
            with self.subTest(bad=bad):
                self.set_skill(body=bad)
                self.validate("skill", error="表头或分隔行")

    def test_listing_scans_only_first_section(self):
        self.validate("listing")
        for word in ("全网首发", "最强"):
            with self.subTest(word=word):
                self.listing.write_text(self.copy.replace("逐单元带读", word), encoding="utf-8")
                self.validate("listing", error=word)
        self.listing.write_text("## 二、上架前核对清单", encoding="utf-8")
        self.validate("listing", error="缺少")

    def test_repo_scan_without_git(self):
        (self.root / ".git").mkdir()
        (self.root / ".git" / "ignore.md").write_text(TOKEN, encoding="utf-8")
        self.output.parent.mkdir()
        (self.output.parent / "ignore.md").write_text(TOKEN, encoding="utf-8")
        self.validate("repo", "--blocklist", self.words)
        (self.root / "notes.md").write_text(f"示例资料\n前缀{TOKEN}后缀\n", encoding="utf-8")
        self.validate("repo", "--blocklist", self.words, error="notes.md:2")
        self.cli(BUILDER, "--blocklist", self.words, error="notes.md:2")
        self.assertFalse(self.output.exists())

    def test_repo_scan_checks_git_index_metadata_and_history(self):
        self.init_git_repo(user_name="Clean User", user_email="dev@my-mac.local")
        path = self.root / "note space.md"
        path.write_text("clean\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "add", "--", path.name], check=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-q", "-m", "init"], check=True)
        # Local hostname email in commit history must be rejected even with clean files.
        self.validate("repo", "--blocklist", self.words, error="本机主机名")

    def test_repo_scan_rejects_deleted_secret_in_git_history(self):
        self.init_git_repo()
        path = self.root / "history.md"
        path.write_text(f"secret {TOKEN}\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "add", "--", path.name], check=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-q", "-m", "add secret"], check=True)
        path.write_text("now clean\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "add", "--", path.name], check=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-q", "-m", "remove secret"], check=True)
        self.validate("repo", "--blocklist", self.words, error="Git 历史对象")

    def test_repo_scan_catches_utf8_chinese_path_and_deleted_utf16_blob(self):
        self.init_git_repo()
        cn_name = "绝密" + "档案.md"
        cn_file = self.root / cn_name
        cn_file.write_text("clean content\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.root), "add", "--", cn_name], check=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-q", "-m", "add chinese path"], check=True)
        cn_words = self.temp / "cn-blocklist.txt"
        cn_words.write_text(f"{cn_name}\n", encoding="utf-8")
        self.validate("repo", "--blocklist", cn_words, error="文件路径命中隐私词表")

        # Also verify deleted UTF-16 file in git history is caught via raw blob inspection.
        utf16_file = self.root / "utf16-note.txt"
        utf16_file.write_bytes(f"clean header\n{TOKEN}\n".encode("utf-16"))
        subprocess.run(["git", "-C", str(self.root), "add", "--", utf16_file.name], check=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-q", "-m", "add utf16 secret"], check=True)
        utf16_file.unlink()
        subprocess.run(["git", "-C", str(self.root), "rm", "-q", "--", utf16_file.name], check=True)
        subprocess.run(["git", "-C", str(self.root), "commit", "-q", "-m", "delete utf16 secret"], check=True)
        self.validate("repo", "--blocklist", self.words, error="Git 历史对象")

    def test_zip_reads_decompressed_body(self):
        name = "paper-deep-read/references/note.md"
        self.make_zip([
            ("paper-deep-read/LICENSE", MIT_TEXT.encode("utf-8")),
            ("paper-deep-read/SKILL.md", self.skill.read_bytes()),
            (name, f"示例资料\n正常文件名\n正文含有 {TOKEN}。\n".encode("utf-8")),
        ], include_defaults=False)
        self.validate("zip", "--allow-no-blocklist")
        self.validate("zip", "--blocklist", self.words, error=f"{name}:3")

    def test_zip_rejects_broken_entry_or_missing_required_files(self):
        # ZIP containing only an unloadable SKILL.md without frontmatter must fail both zip and all.
        self.make_zip([("paper-deep-read/SKILL.md", b"# Broken without frontmatter\n")], include_defaults=False)
        self.validate("zip", "--blocklist", self.words, error="缺少必需文件")
        self.validate("all", "--blocklist", self.words, error="缺少 frontmatter")

        # ZIP with all required files but invalid SKILL.md content inside ZIP must also fail.
        self.make_zip([
            ("paper-deep-read/LICENSE", MIT_TEXT.encode("utf-8")),
            ("paper-deep-read/SKILL.md", b"---\nname: paper-deep-read\ndescription: 9.9\xe5\x85\x83\n---\n" + TABLE.encode("utf-8")),
            ("paper-deep-read/references/note.md", b"ok\n"),
        ], include_defaults=False)
        self.validate("zip", "--blocklist", self.words, error="description 包含禁词")

    def test_zip_paths_root_depth_and_junk(self):
        prefix = "paper-deep-read/"
        for name in ("/absolute.md", "../note.md", r"C:\note.md", prefix + "../../note.md",
                     prefix + r"..\note.md", "other/note.md", prefix + "a/b/c.md",
                     prefix + ".DS_Store", prefix + "__MACOSX/note.md", prefix + "references/._x",
                     prefix + "notes.zip"):
            with self.subTest(name=name):
                self.make_zip([(name, b"clean")])
                self.validate("zip", "--blocklist", self.words, error=repr(name))
        self.make_zip([(prefix, b""), (prefix + "SKILL.md/", b"")], include_defaults=False)
        self.validate("zip", "--blocklist", self.words, error="缺少必需文件")

    def test_zip_rejects_dir_file_path_collision(self):
        self.make_zip([
            ("paper-deep-read/SKILL.md/", b""),
            ("paper-deep-read/LICENSE", MIT_TEXT.encode("utf-8")),
            ("paper-deep-read/SKILL.md", self.skill.read_bytes()),
            ("paper-deep-read/references/note.md", self.note.read_bytes()),
        ], include_defaults=False)
        self.validate("zip", "--blocklist", self.words, error="目录与文件路径冲突")
        self.validate("all", "--blocklist", self.words, error="目录与文件路径冲突")

    def test_crlf_skill_builds_and_validates(self):
        crlf_doc = self.skill.read_text(encoding="utf-8").replace("\n", "\r\n")
        self.skill.write_bytes(crlf_doc.encode("utf-8"))
        self.cli(BUILDER, "--blocklist", self.words)
        self.validate("all", "--blocklist", self.words)

    def test_builder_refuses_to_overwrite_unrelated_or_tracked_files(self):
        readme = self.root / "README.md"
        readme.write_text("# Original README\n", encoding="utf-8")
        self.cli(BUILDER, "--allow-no-blocklist", "--output", readme, error="必须以 .zip 结尾")
        self.assertEqual(readme.read_text(encoding="utf-8"), "# Original README\n")

        backup_zip = self.root / "dist" / "manual-backup.zip"
        backup_zip.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(backup_zip, "w") as zf:
            zf.writestr("backup/important.txt", "do not lose")
        backup_bytes = backup_zip.read_bytes()
        self.cli(BUILDER, "--allow-no-blocklist", "--output", backup_zip, error="拒绝覆盖无关文件")
        self.assertEqual(backup_zip.read_bytes(), backup_bytes)

        self.init_git_repo()
        tracked_zip = self.root / "tracked.zip"
        tracked_zip.write_bytes(b"original tracked zip")
        subprocess.run(["git", "-C", str(self.root), "add", "--", "tracked.zip"], check=True)
        self.cli(BUILDER, "--allow-no-blocklist", "--output", tracked_zip, error="已跟踪文件")
        self.assertEqual(tracked_zip.read_bytes(), b"original tracked zip")

    def test_zip_missing_corrupt_oversized_and_failed_build_cleanup(self):
        self.validate("zip", "--allow-no-blocklist", error="不存在")
        self.output.parent.mkdir()
        self.output.write_bytes(b"broken ZIP")
        self.validate("zip", "--allow-no-blocklist", error="FAIL zip")
        self.cli(BUILDER, "--allow-no-blocklist", error="拒绝覆盖无关文件")
        self.assertEqual(self.output.read_bytes(), b"broken ZIP")

        self.output.unlink()
        self.cli(BUILDER, "--allow-no-blocklist")
        valid_bytes = self.output.read_bytes()
        self.config["max_zip_bytes"] = 1
        self.save_manifest()
        self.cli(BUILDER, "--blocklist", self.words, error="max_zip_bytes")
        self.assertEqual(self.output.read_bytes(), valid_bytes)
        self.assertEqual(list(self.output.parent.iterdir()), [self.output])
        self.output.unlink()
        self.cli(BUILDER, "--blocklist", self.words, error="max_zip_bytes")
        self.assertEqual(list(self.output.parent.iterdir()), [])


if __name__ == "__main__":
    unittest.main()

"""Build a deterministic ZIP strictly from manifest.required_files after full validation."""

from pathlib import Path
import subprocess
from tempfile import NamedTemporaryFile
import zipfile

import validate_skill as validator


def is_existing_skill_package(output, skill_name):
    try:
        with zipfile.ZipFile(output) as archive:
            entries = archive.infolist()
    except (OSError, zipfile.BadZipFile):
        return False
    files = [info.orig_filename for info in entries if not info.is_dir()]
    if not files:
        return False
    prefix = f"{skill_name}/"
    return all(name.startswith(prefix) for name in files) and f"{prefix}SKILL.md" in files


def ensure_safe_output_path(output, root, source, manifest):
    resolved_output = output.resolve()
    if output.suffix.lower() != ".zip":
        raise ValueError(f"构建输出路径必须以 .zip 结尾，拒绝写入 {output}")
    if validator.inside(resolved_output, source):
        raise ValueError("构建输出路径位于技能源目录中")
    if output.is_symlink() or output.is_dir():
        raise ValueError(f"构建输出路径是目录或符号链接，拒绝覆盖 {output}")
    git = validator.git_root(root)
    if git is not None and validator.inside(resolved_output, root.resolve()):
        rel = resolved_output.relative_to(root.resolve()).as_posix()
        tracked = subprocess.run(git + ["ls-files", "--error-unmatch", "--", rel], capture_output=True)
        if tracked.returncode == 0:
            raise ValueError(f"构建输出路径指向 Git 已跟踪文件，拒绝覆盖 {rel}")
    if output.exists() and not is_existing_skill_package(output, manifest["skill_name"]):
        raise ValueError(f"目标 ZIP 不是本技能已有交付包，拒绝覆盖无关文件 {output}")


def write_zip(path, source, manifest):
    skill_name = manifest["skill_name"]
    required = sorted(validator.normalized_required_files(manifest))
    with zipfile.ZipFile(path, "w") as archive:
        for rel in required:
            file = source / rel
            name = f"{skill_name}/{rel}"
            entry = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, file.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
    return len(required)


def main():
    parser = validator.common_parser(__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    checks = validator.Checks()
    try:
        words = validator.load_blocklist(args.blocklist, True, args.allow_no_blocklist)
        root, manifest = validator.load_manifest(args.manifest)
        source = (root / manifest["source_dir"]).resolve()
        output = args.output if args.output is not None else root / manifest["output_zip"]
        ensure_safe_output_path(output, root, source, manifest)

        validator.validate("skill", root, manifest, checks, words)
        validator.validate("listing", root, manifest, checks, words)
        validator.validate("repo", root, manifest, checks, words)
        if not checks.ok:
            return 1

        output.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=output.parent, suffix=".zip", delete=False) as temp:
            candidate = Path(temp.name)
        try:
            count = write_zip(candidate, source, manifest)
            validator.validate("zip", root, manifest, checks, words, candidate)
            if not checks.ok:
                return 1
            size = candidate.stat().st_size
            candidate.replace(output)
        finally:
            candidate.unlink(missing_ok=True)
    except validator.INPUT_ERRORS as error:
        checks.report("构建", [error])
        return 1
    print(f"PASS 构建完成 {output}（{count} 个文件，{size} 字节）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

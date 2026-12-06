"""Build a deterministic ZIP and publish it after validation."""

from pathlib import Path
from tempfile import NamedTemporaryFile
import zipfile

import validate_skill as validator


def write_zip(path, source, skill_name):
    files = sorted(validator.skill_files(source), key=lambda item: item.relative_to(source).as_posix())
    with zipfile.ZipFile(path, "w") as archive:
        for file in files:
            name = f"{skill_name}/{file.relative_to(source).as_posix()}"
            entry = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, file.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
    return len(files)


def main():
    parser = validator.common_parser(__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    checks = validator.Checks()
    try:
        words = validator.load_blocklist(args.blocklist, True, args.allow_no_blocklist)
        root, manifest = validator.load_manifest(args.manifest)
        validator.validate("skill", root, manifest, checks, words)
        validator.validate("repo", root, manifest, checks, words)
        if not checks.ok:
            return 1

        source = (root / manifest["source_dir"]).resolve()
        output = args.output if args.output is not None else root / manifest["output_zip"]
        if validator.inside(output.resolve(), source):
            raise ValueError("构建输出路径位于技能源目录中")
        output.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=output.parent, suffix=".zip", delete=False) as temp:
            candidate = Path(temp.name)
        try:
            count = write_zip(candidate, source, manifest["skill_name"])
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

"""Validate the Markdown skill, listing, repository and distribution ZIP."""

import argparse
import codecs
import io
import json
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import subprocess
from urllib.parse import unquote, urlsplit
import zipfile
import zlib


DEFAULT_MANIFEST = Path(__file__).resolve().parents[1] / "packaging" / "manifest.json"
FIELDS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
MARKETING = re.compile("第一|最好|最强|最优|免费|促销|全网首发|9块9")
PRICE = re.compile(
    r"(?:\d+(?:\.\d+)?|[零〇一二两三四五六七八九十百千万亿]+)\s*元"
    r"|元\s*[/／]\s*[次月年周]|[¥￥]|美元|人民币|RMB|USD|CNY|买断|订阅|支付宝|微信支付|SkillPay|付费技能|收费",
    re.IGNORECASE,
)
SCRIPTS = {".py", ".sh", ".js", ".ts", ".exe", ".bat"}
TABLE = "| 名称 | 一句话 | 在我的实验里 | 易混淆 | 掌握 |\n| --- | --- | --- | --- | --- |"


class Checks:
    def __init__(self):
        self.ok = True

    def report(self, label, errors=()):
        errors = list(errors)
        print(f"{'FAIL' if errors else 'PASS'} {label}")
        for error in errors:
            print(f"  {error}")
        if errors:
            self.ok = False


def load_manifest(path):
    path = path.resolve()
    manifest = json.loads(path.read_text(encoding="utf-8"))
    root = path.parent.parent if path.parent.name == "packaging" else path.parent
    return root, manifest


def load_blocklist(path, required, allow_missing):
    if path is None:
        if required and not allow_missing:
            raise ValueError("需要 --blocklist 指定词表，或显式指定 --allow-no-blocklist")
        return ()
    if not path.is_file():
        raise ValueError(f"--blocklist 词表文件不存在或不是普通文件 {path}")
    with path.open(encoding="utf-8-sig") as stream:
        lines = (line.strip() for line in stream)
        return tuple(line.casefold() for line in lines if line and not line.startswith("#"))


# Only scalar fields and one level of metadata are needed. Never construct YAML objects.
QUOTED = r"""(?:"(?:\\.|[^"\\])*"|'(?:''|[^'])*')"""
PAIR = re.compile(rf"({QUOTED}|[^\s:#][^\n]*?) *:(?=\s|$) *(.*)")
NON_STRING = re.compile(
    r"~|null|true|false|[-+]?(?:0o[0-7]+|0x[0-9a-f]+|\.inf|\.nan|"
    r"(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?)", re.IGNORECASE,
)
ESCAPES = {
    "0": "\0", "a": "\a", "b": "\b", "t": "\t", "n": "\n", "v": "\v",
    "f": "\f", "r": "\r", "e": "\x1b", " ": " ", '"': '"', "/": "/", "\\": "\\",
    "N": "\x85", "_": "\xa0", "L": "\u2028", "P": "\u2029",
}


def yaml_escape(match):
    code = match[0][1:]
    if code in ESCAPES:
        return ESCAPES[code]
    if len(code) > 1:
        return chr(int(code[1:], 16))
    raise ValueError(f"不支持的 YAML 转义 {match[0]!r}")


def string_scalar(raw):
    if raw.startswith(('"', "'")):
        quoted = re.fullmatch(rf"({QUOTED})(?:\s+#.*)?", raw)
        if not quoted:
            raise ValueError("引号字符串格式错误")
        value = quoted[1][1:-1]
        if raw.startswith("'"):
            return value.replace("''", "'")
        return re.sub(r"\\(?:x[\da-fA-F]{2}|u[\da-fA-F]{4}|U[\da-fA-F]{8}|.)", yaml_escape, value)
    value = re.split(r"(?:^|\s+)#", raw, maxsplit=1)[0].rstrip()
    if (not value or NON_STRING.fullmatch(value) or value[0] in "!&*[]{}|>@`%,"
            or re.search(r"(?:^[-?:]|:)(?:\s|$)", value)):
        raise ValueError("字段和 metadata 键值必须是字符串，数字等字面量请加引号")
    return value


def indent(line):
    return len(line) - len(line.lstrip(" "))


def block_scalar(lines, start, parent_indent, marker):
    end = start
    margin = None
    while end < len(lines):
        line = lines[end]
        if line.strip():
            if indent(line) <= parent_indent or (margin is not None and indent(line) < margin):
                break
            if margin is None:
                margin = indent(line)
        end += 1
    value = "".join(line[margin:] + "\n" for line in lines[start:end])
    if marker.startswith(">"):
        # Ordinary adjacent lines fold to a space. Blank and more-indented lines keep breaks.
        value = re.sub(r"(?m)^(\S[^\n]*)\n(\n*)(?=\S)", lambda m: m[1] + (m[2] or " "), value)
    if not marker.endswith("+"):
        clipped = value.rstrip("\n")
        value = clipped + ("\n" if clipped and not marker.endswith("-") else "")
    return value, end


def parse_fields(lines, index=0, level=0):
    fields = {}
    while index < len(lines):
        line = lines[index]
        if not line.strip() or line.lstrip().startswith("#"):
            index += 1
            continue
        if indent(line) < level:
            break
        entry = PAIR.fullmatch(line[level:].rstrip())
        if indent(line) != level or not entry:
            raise ValueError(f"frontmatter 第 {index + 2} 行不是有效的扁平键值对")
        key = string_scalar(entry[1])
        if key in fields:
            raise ValueError(f"frontmatter 键重复 {key!r}")
        raw = entry[2].strip()
        marker = re.split(r"(?:^|\s+)#", raw, maxsplit=1)[0]
        index += 1
        if level == 0 and key == "metadata":
            if marker == "{}":
                fields[key] = {}
                continue
            while index < len(lines) and (not lines[index].strip() or lines[index].lstrip().startswith("#")):
                index += 1
            if marker or index == len(lines) or not indent(lines[index]):
                raise ValueError("metadata 必须是扁平字符串映射")
            fields[key], index = parse_fields(lines, index, indent(lines[index]))
        elif re.fullmatch(r"[>|][-+]?", marker):
            fields[key], index = block_scalar(lines, index, level, marker)
        else:
            fields[key] = string_scalar(raw)
    return fields, index


def frontmatter(document):
    lines = document.split("\n")
    if lines[0].rstrip() != "---":
        raise ValueError("SKILL.md 缺少 frontmatter 起始行")
    for end in range(1, len(lines)):
        if lines[end].rstrip() == "---":
            fields, _ = parse_fields(lines[1:end])
            return fields, "\n".join(lines[end + 1:])
    raise ValueError("SKILL.md 缺少 frontmatter 结束行")


def junk(name):
    return name in {".DS_Store", "__MACOSX"} or name.startswith("._")


def walk_error(error):
    raise error


def inside(path, root):
    return path == root or root in path.parents


def tree_errors(source, manifest):
    for name in manifest["required_files"]:
        path = source / name
        if not inside(path.resolve(), source) or not path.is_file():
            yield f"缺少包内必需文件 {name}"
    for directory, dirs, files in os.walk(source, onerror=walk_error):
        for name in sorted(dirs + files):
            path = Path(directory) / name
            relative = path.relative_to(source)
            if len(relative.parts) > manifest["max_dir_depth"]:
                yield f"{relative} 超出目录深度限制"
            if junk(name):
                yield f"{relative} 是系统垃圾文件或目录"
            if name in files and path.suffix.lower() in SCRIPTS:
                yield f"{relative} 是脚本或可执行文件"
            if not inside(path.resolve(), source):
                yield f"{relative} 指向技能目录外"
            elif path.is_symlink() and (name in dirs or not path.is_file()):
                yield f"{relative} 不是可打包的普通文件链接"
            elif name in files and not path.is_file():
                yield f"{relative} 不是普通文件"


LINK_END = re.compile(r"""(?:\s+(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\((?:\\.|[^()\\])*\)))?\s*\)""")


def link_destination(body, start):
    while start < len(body) and body[start].isspace():
        start += 1
    if body[start:start + 1] == "<":
        match = re.match(r"<((?:\\.|[^<>\n\\])*)>", body[start:])
        if match and LINK_END.match(body, start + match.end()):
            return match[1]
        return None

    # An unquoted destination ends at whitespace or an unmatched closing parenthesis.
    end = start
    depth = 0
    while end < len(body) and not body[end].isspace():
        char = body[end]
        if char == "\\" and end + 1 < len(body):
            end += 2
            continue
        if char == "(":
            depth += 1
        elif char == ")":
            if not depth:
                break
            depth -= 1
        end += 1
    if depth == 0 and LINK_END.match(body, end):
        return re.sub(r"\\([()])", r"\1", body[start:end])
    return None


def link_destinations(body):
    fence = r"(?ms)^ {0,3}(?P<run>(?P<mark>[`~])(?P=mark){2,})[^\n]*\n.*?(?:^ {0,3}(?P=run)(?P=mark)*[ \t]*$|\Z)"
    body = re.sub(fence, "\n", body)
    body = re.sub(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)", " ", body, flags=re.DOTALL)
    brackets = 0
    for token in re.finditer(r"\\.|\n[ \t]*\n|\[|\]", body):
        if token[0] == "[":
            brackets += 1
        elif token[0] == "]" and brackets:
            brackets -= 1
            if body.startswith("(", token.end()):
                target = link_destination(body, token.end() + 1)
                if target is not None:
                    yield target
        elif token[0].startswith("\n"):
            brackets = 0


def link_errors(body, source):
    for target in link_destinations(body):
        url = urlsplit(target)
        if url.scheme.lower() in {"http", "https", "mailto"} or target.startswith("#"):
            continue
        name = unquote(url.path)
        if url.netloc or PureWindowsPath(name).anchor or not inside((source / name).resolve(), source):
            yield f"链接超出技能目录 {target}"
        elif not (source / name).is_file():
            yield f"链接文件不存在 {target}"


def validate_skill(root, manifest, checks):
    directory = root / manifest["source_dir"]
    source = directory.resolve()
    checks.report("skill 文件结构", tree_errors(source, manifest))
    skill_file = source / "SKILL.md"
    if not inside(skill_file.resolve(), source) or not skill_file.is_file():
        raise ValueError("缺少包内普通文件 SKILL.md")
    document = skill_file.read_text(encoding="utf-8-sig")
    fields, body = frontmatter(document)
    checks.report("skill frontmatter 字段及 metadata", (
        f"未知顶层字段 {key}" for key in sorted(fields.keys() - FIELDS)
    ))
    name = fields.get("name", "")
    valid_name = (1 <= len(name) <= 64 and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name)
                  and name == directory.name == manifest["skill_name"])
    checks.report("skill name", [] if valid_name else ["格式非法或与目录名、manifest 不一致"])
    description = fields.get("description", "")
    errors = []
    if not description.strip() or len(description) > 1024:
        errors.append("description 必须非空且不超过 1024 字符")
    for pattern in (PRICE, MARKETING):
        hit = pattern.search(description)
        if hit:
            errors.append(f"description 包含禁词 {hit[0]!r}")
    checks.report("skill description", errors)
    checks.report("skill 相对链接", link_errors(body, source))
    checks.report("skill 新概念表格", [] if f"\n{TABLE}\n" in f"\n{body}\n" else ["表头或分隔行缺失"])


def validate_listing(root, manifest, checks):
    document = (root / manifest["listing_doc"]).read_text(encoding="utf-8-sig")
    section = re.search(r"(?ms)^##[ \t]+一、.*?(?=^##[ \t]+|\Z)", document)
    if not section:
        raise ValueError("上架文案缺少「## 一、」章节")
    checks.report("listing 第一节文案", (f"包含营销词 {hit[0]!r}" for hit in MARKETING.finditer(section[0])))


def privacy_errors(stream, label, words):
    prefix = stream.read(4)
    stream.seek(0)
    encoding = "utf-8-sig"
    if prefix.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        encoding = "utf-32"
    elif prefix.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encoding = "utf-16"
    with io.TextIOWrapper(stream, encoding=encoding, errors="replace") as lines:
        for number, line in enumerate(lines, 1):
            folded = line.casefold()
            if any(word in folded for word in words):
                yield f"{label}:{number} 命中隐私词表"


def repo_files(root):
    git = ["git", "-C", str(root)]
    if (root / ".git").exists():
        top = subprocess.run(git + ["rev-parse", "--show-toplevel"], capture_output=True)
        if top.returncode == 0 and Path(os.fsdecode(top.stdout.rstrip(b"\n"))).resolve() == root:
            result = subprocess.run(git + ["ls-files", "-z"], capture_output=True, check=True)
            for name in result.stdout.split(b"\0"):
                if name:
                    yield root / os.fsdecode(name)
            return
    for directory, dirs, files in os.walk(root, onerror=walk_error):
        dirs[:] = sorted(name for name in dirs if name != ".git" and Path(directory, name) != root / "dist")
        for name in sorted(files):
            if name != ".git":
                yield Path(directory) / name


def skill_files(source):
    for directory, dirs, files in os.walk(source, onerror=walk_error):
        dirs[:] = [name for name in dirs if not junk(name)]
        for name in files:
            if not junk(name):
                yield Path(directory) / name


def scan_files(root, paths, words):
    for path in paths:
        label = path.relative_to(root)
        if not inside(path.resolve(), root) or not path.is_file():
            yield f"{label} 无法作为仓库内普通文件扫描"
            continue
        with path.open("rb") as stream:
            yield from privacy_errors(stream, label, words)


def zip_structure_errors(entries, manifest):
    skill_name = manifest["skill_name"]
    if not any(info.orig_filename == f"{skill_name}/SKILL.md" for info in entries):
        yield f"ZIP 缺少 {skill_name}/SKILL.md"
    for info in entries:
        name = info.orig_filename
        parts = (name[:-1] if name.endswith("/") else name).split("/")
        if ("\0" in name or "\\" in name
                or any(part in {"", ".", ".."} or PureWindowsPath(part).drive for part in parts)):
            yield f"ZIP 路径不安全 {name!r}"
        if parts[0] != skill_name or "/" not in name:
            yield f"ZIP 顶层目录错误 {name!r}"
        if len(parts) - 1 > manifest["max_dir_depth"]:
            yield f"ZIP 目录深度超限 {name!r}"
        if any(junk(part) for part in parts):
            yield f"ZIP 包含系统垃圾 {name!r}"
        if stat.S_ISLNK(info.external_attr >> 16):
            yield f"ZIP 包含符号链接 {name!r}"
        if info.is_dir() and info.file_size:
            yield f"ZIP 目录条目含有文件正文 {name!r}"


def zip_privacy_errors(archive, words):
    for info in archive.infolist():
        name = info.orig_filename
        if any(word in name.casefold() for word in words):
            yield f"ZIP 条目名命中隐私词表 {name!r}"
        if not info.is_dir():
            with archive.open(info) as stream:
                yield from privacy_errors(stream, name, words)


def validate_zip(path, manifest, checks, words):
    if not path.is_file():
        checks.report("zip 文件", [f"ZIP 文件不存在 {path}"])
        return
    if path.stat().st_size > manifest["max_zip_bytes"]:
        checks.report("zip 体积", ["ZIP 体积超出 max_zip_bytes"])
        return
    checks.report("zip 体积")
    with zipfile.ZipFile(path) as archive:
        checks.report("zip 目录结构", zip_structure_errors(archive.infolist(), manifest))
        checks.report(f"zip 条目名及解压正文隐私扫描（{len(words)} 个词）", zip_privacy_errors(archive, words))


def validate(target, root, manifest, checks, words, zip_path=None):
    if target == "skill":
        validate_skill(root, manifest, checks)
        if words:
            source = (root / manifest["source_dir"]).resolve()
            checks.report("skill 正文隐私扫描", scan_files(source, skill_files(source), words))
    elif target == "listing":
        validate_listing(root, manifest, checks)
    elif target == "repo":
        checks.report(f"repo 正文隐私扫描（{len(words)} 个词）", scan_files(root, repo_files(root), words))
    elif target == "zip":
        path = zip_path if zip_path is not None else root / manifest["output_zip"]
        validate_zip(path, manifest, checks, words)


INPUT_ERRORS = (OSError, ValueError, KeyError, TypeError, RuntimeError, EOFError, zlib.error, zipfile.BadZipFile,
                subprocess.CalledProcessError)


def common_parser(description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--blocklist", type=Path)
    parser.add_argument("--allow-no-blocklist", action="store_true")
    return parser


def main():
    parser = common_parser(__doc__)
    parser.add_argument("--target", choices=("skill", "repo", "zip", "listing", "all"), default="all")
    parser.add_argument("--zip", type=Path)
    args = parser.parse_args()
    checks = Checks()
    try:
        words = load_blocklist(args.blocklist, args.target in {"repo", "zip", "all"}, args.allow_no_blocklist)
        root, manifest = load_manifest(args.manifest)
    except INPUT_ERRORS as error:
        checks.report("校验参数", [error])
        return 1
    targets = ("skill", "listing", "repo", "zip") if args.target == "all" else (args.target,)
    for target in targets:
        try:
            validate(target, root, manifest, checks, words, args.zip)
        except INPUT_ERRORS as error:
            checks.report(target, [error])
    return int(not checks.ok)


if __name__ == "__main__":
    raise SystemExit(main())

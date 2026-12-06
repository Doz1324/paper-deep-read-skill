"""Validate the Markdown skill, listing, repository (including Git history) and distribution ZIP."""

import argparse
import codecs
import io
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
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
DISALLOWED_EXTENSIONS = {
    ".py", ".sh", ".js", ".ts", ".exe", ".bat",
    ".zip", ".tar", ".gz", ".tgz", ".7z", ".rar", ".bz2", ".xz",
}
TABLE = "| 名称 | 一句话 | 在我的实验里 | 易混淆 | 掌握 |\n| --- | --- | --- | --- | --- |"
LOCAL_HOST_EMAIL = re.compile(r"@[^\s@]+\.(?:local|localhost|lan|home|internal)$|@localhost$", re.IGNORECASE)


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
        words = tuple(line.casefold() for line in lines if line and not line.startswith("#"))
    if not words:
        raise ValueError(f"--blocklist 词表不能为空（至少包含 1 个非注释词条） {path}")
    return words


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


def normalized_required_files(manifest):
    files = []
    seen = set()
    for raw in manifest["required_files"]:
        if not isinstance(raw, str) or not raw or raw.startswith("/") or "\\" in raw:
            raise ValueError(f"manifest.required_files 路径非法 {raw!r}")
        parts = PurePosixPath(raw).parts
        if any(part in {"", ".", ".."} or PureWindowsPath(part).drive for part in parts):
            raise ValueError(f"manifest.required_files 路径不安全 {raw!r}")
        rel = "/".join(parts)
        if rel not in seen:
            seen.add(rel)
            files.append(rel)
    return files


def license_errors(content_bytes, root, manifest, label):
    if manifest.get("license") == "MIT":
        text = content_bytes.decode("utf-8-sig", errors="replace")
        if "MIT License" not in text or "Permission is hereby granted" not in text:
            yield f"{label} 缺少完整 MIT 版权与许可声明"
    root_license = root / "LICENSE"
    if root_license.is_file() and content_bytes != root_license.read_bytes():
        yield f"{label} 与仓库根目录 LICENSE 内容不一致"


def tree_errors(root, source, manifest):
    required = normalized_required_files(manifest)
    required_set = set(required)
    if manifest.get("license") == "MIT" and "LICENSE" not in required_set:
        yield "MIT 开源发布包必须在 manifest.required_files 中包含 LICENSE"
    for name in required:
        path = source / name
        if not inside(path.resolve(), source) or not path.is_file():
            yield f"缺少包内必需文件 {name}"
        elif name == "LICENSE":
            yield from license_errors(path.read_bytes(), root, manifest, "skill/LICENSE")

    for directory, dirs, files in os.walk(source, onerror=walk_error):
        for name in sorted(dirs + files):
            path = Path(directory) / name
            relative = path.relative_to(source)
            rel_posix = relative.as_posix()
            if len(relative.parts) > manifest["max_dir_depth"]:
                yield f"{relative} 超出目录深度限制"
            if junk(name):
                yield f"{relative} 是系统垃圾文件或目录"
            if name in files and path.suffix.lower() in DISALLOWED_EXTENSIONS:
                yield f"{relative} 是禁止打包的脚本或压缩附件"
            if not inside(path.resolve(), source):
                yield f"{relative} 指向技能目录外"
            elif path.is_symlink() and (name in dirs or not path.is_file()):
                yield f"{relative} 不是可打包的普通文件链接"
            elif name in files and not path.is_file():
                yield f"{relative} 不是普通文件"
            elif name in files and rel_posix not in required_set:
                yield f"{relative} 未在 manifest.required_files 白名单中（防止私密或多余文件混入）"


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


def normalize_relative_link(target):
    url = urlsplit(target)
    if url.scheme.lower() in {"http", "https", "mailto"} or target.startswith("#"):
        return None, None
    name = unquote(url.path)
    if url.netloc or PureWindowsPath(name).anchor or name.startswith("/"):
        return None, f"链接超出技能目录 {target}"
    parts = []
    for part in PurePosixPath(name).parts:
        if part in {"", "."}:
            continue
        if part == "..":
            if not parts:
                return None, f"链接超出技能目录 {target}"
            parts.pop()
        else:
            parts.append(part)
    if not parts:
        return None, f"链接目标为空 {target}"
    return "/".join(parts), None


def link_errors_fs(body, source):
    for target in link_destinations(body):
        rel, err = normalize_relative_link(target)
        if err:
            yield err
            continue
        if rel is None:
            continue
        resolved = (source / rel).resolve()
        if not inside(resolved, source):
            yield f"链接超出技能目录 {target}"
        elif not (source / rel).is_file():
            yield f"链接文件不存在 {target}"


def link_errors_set(body, available_files):
    for target in link_destinations(body):
        rel, err = normalize_relative_link(target)
        if err:
            yield err
            continue
        if rel is None:
            continue
        if rel not in available_files:
            yield f"ZIP 内链接文件不存在 {target}"


def validate_skill_document(document, expected_dir_name, manifest, checks, prefix, link_checker):
    document = document.replace("\r\n", "\n").replace("\r", "\n")
    fields, body = frontmatter(document)
    checks.report(f"{prefix} frontmatter 字段及 metadata", (
        f"未知顶层字段 {key}" for key in sorted(fields.keys() - FIELDS)
    ))
    name = fields.get("name", "")
    valid_name = (1 <= len(name) <= 64 and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name)
                  and name == expected_dir_name == manifest["skill_name"])
    checks.report(f"{prefix} name", [] if valid_name else ["格式非法或与目录名、manifest 不一致"])
    description = fields.get("description", "")
    errors = []
    if not description.strip() or len(description) > 1024:
        errors.append("description 必须非空且不超过 1024 字符")
    for pattern in (PRICE, MARKETING):
        hit = pattern.search(description)
        if hit:
            errors.append(f"description 包含禁词 {hit[0]!r}")
    checks.report(f"{prefix} description", errors)
    checks.report(f"{prefix} 相对链接", link_checker(body))
    checks.report(f"{prefix} 新概念表格", [] if f"\n{TABLE}\n" in f"\n{body}\n" else ["表头或分隔行缺失"])


def validate_skill(root, manifest, checks):
    directory = root / manifest["source_dir"]
    source = directory.resolve()
    checks.report("skill 文件结构", tree_errors(root, source, manifest))
    skill_file = source / "SKILL.md"
    if not inside(skill_file.resolve(), source) or not skill_file.is_file():
        raise ValueError("缺少包内普通文件 SKILL.md")
    document = skill_file.read_text(encoding="utf-8-sig")
    validate_skill_document(
        document,
        directory.name,
        manifest,
        checks,
        "skill",
        lambda body: link_errors_fs(body, source),
    )


def validate_listing(root, manifest, checks):
    document = (root / manifest["listing_doc"]).read_text(encoding="utf-8-sig")
    section = re.search(r"(?ms)^##[ \t]+一、.*?(?=^##[ \t]+|\Z)", document)
    if not section:
        raise ValueError("上架文案缺少「## 一、」章节")
    checks.report("listing 第一节文案", (f"包含营销词 {hit[0]!r}" for hit in MARKETING.finditer(section[0])))


def privacy_errors(stream, label, words):
    if not words:
        return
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


def git_root(root):
    if not (root / ".git").exists():
        return None
    top = subprocess.run(["git", "-C", str(root), "rev-parse", "--show-toplevel"], capture_output=True)
    if top.returncode == 0 and Path(os.fsdecode(top.stdout.rstrip(b"\n"))).resolve() == root.resolve():
        return ["git", "-C", str(root)]
    return None


def repo_files(root):
    git = git_root(root)
    if git is not None:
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


def git_history_errors(root, words):
    git = git_root(root)
    if git is None:
        return
    has_head = subprocess.run(git + ["rev-parse", "--verify", "HEAD"], capture_output=True)
    if has_head.returncode != 0:
        return
    meta = subprocess.run(
        git + ["log", "HEAD", "--format=%h%x1f%an%x1f%ae%x1f%cn%x1f%ce%x1f%s%x1f%b%x1e"],
        capture_output=True,
        check=True,
    )
    for record in meta.stdout.decode("utf-8", errors="replace").split("\x1e"):
        record = record.strip("\n")
        if not record:
            continue
        parts = record.split("\x1f")
        if len(parts) < 7:
            continue
        sha, an, ae, cn, ce, subj, body = parts[:7]
        for role, email in (("作者邮箱", ae), ("提交者邮箱", ce)):
            if LOCAL_HOST_EMAIL.search(email):
                yield f"Git 提交 {sha} {role}包含本机主机名 ({email})"
        if words:
            combined = "\n".join((an, ae, cn, ce, subj, body)).casefold()
            if any(word in combined for word in words):
                yield f"Git 提交 {sha} 元数据或提交说明命中隐私词表"
    if words:
        objects = subprocess.run(
            git + ["rev-list", "--objects", "HEAD"],
            capture_output=True,
            check=True,
        )
        oid_to_path = {}
        for raw_line in objects.stdout.splitlines():
            if not raw_line:
                continue
            parts = raw_line.split(b" ", 1)
            oid = parts[0].decode("ascii", errors="replace")
            path_str = parts[1].decode("utf-8", errors="replace") if len(parts) > 1 else ""
            if path_str:
                oid_to_path.setdefault(oid, path_str)
                if any(word in path_str.casefold() for word in words):
                    yield f"Git 历史路径 {path_str} 命中隐私词表"
        if oid_to_path:
            query = "".join(f"{oid}\n" for oid in oid_to_path).encode("ascii")
            types = subprocess.run(
                git + ["cat-file", "--batch-check=%(objectname) %(objecttype)"],
                input=query,
                capture_output=True,
                check=True,
            )
            for line in types.stdout.decode("ascii", errors="replace").splitlines():
                tokens = line.split(" ", 1)
                if len(tokens) == 2 and tokens[1] == "blob":
                    oid = tokens[0]
                    label = f"Git 历史对象 {oid[:7]}({oid_to_path[oid]})"
                    blob = subprocess.run(
                        git + ["cat-file", "blob", oid],
                        capture_output=True,
                        check=True,
                    )
                    for hit in privacy_errors(io.BytesIO(blob.stdout), label, words):
                        yield hit
                        break


def required_source_paths(source, manifest):
    for rel in normalized_required_files(manifest):
        yield source / rel


def scan_files(root, paths, words):
    for path in paths:
        label = path.relative_to(root)
        label_posix = label.as_posix()
        if words and any(word in label_posix.casefold() for word in words):
            yield f"{label_posix} 文件路径命中隐私词表"
        if not inside(path.resolve(), root) or not path.is_file():
            yield f"{label} 无法作为仓库内普通文件扫描"
            continue
        with path.open("rb") as stream:
            yield from privacy_errors(stream, label, words)


def zip_structure_errors(entries, manifest):
    skill_name = manifest["skill_name"]
    expected = {f"{skill_name}/{rel}" for rel in normalized_required_files(manifest)}
    seen_files = set()
    seen_dirs = set()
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
        if info.is_dir():
            if info.file_size:
                yield f"ZIP 目录条目含有文件正文 {name!r}"
            seen_dirs.add("/".join(parts))
            continue
        if Path(name).suffix.lower() in DISALLOWED_EXTENSIONS:
            yield f"ZIP 包含禁止的脚本或压缩附件 {name!r}"
        if name in seen_files:
            yield f"ZIP 包含重复条目 {name!r}"
        seen_files.add(name)
        if name not in expected:
            yield f"ZIP 包含白名单外多余文件 {name!r}"
    implied_dirs = set()
    for file_path in seen_files:
        file_parts = file_path.split("/")
        for depth in range(1, len(file_parts)):
            implied_dirs.add("/".join(file_parts[:depth]))
    for conflict in sorted(seen_files & (seen_dirs | implied_dirs)):
        yield f"ZIP 目录与文件路径冲突 {conflict!r}"
    for missing in sorted(expected - seen_files):
        yield f"ZIP 缺少必需文件 {missing}"


def zip_privacy_errors(archive, words):
    if not words:
        return
    for info in archive.infolist():
        name = info.orig_filename
        if any(word in name.casefold() for word in words):
            yield f"ZIP 条目名命中隐私词表 {name!r}"
        if not info.is_dir():
            with archive.open(info) as stream:
                yield from privacy_errors(stream, name, words)


def validate_zip(root, path, manifest, checks, words):
    if not path.is_file():
        checks.report("zip 文件", [f"ZIP 文件不存在 {path}"])
        return
    if path.stat().st_size > manifest["max_zip_bytes"]:
        checks.report("zip 体积", ["ZIP 体积超出 max_zip_bytes"])
        return
    checks.report("zip 体积")
    skill_name = manifest["skill_name"]
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        checks.report("zip 目录结构与白名单", zip_structure_errors(entries, manifest))
        available = {
            info.orig_filename[len(skill_name) + 1:]
            for info in entries
            if not info.is_dir() and info.orig_filename.startswith(f"{skill_name}/")
        }
        skill_entry = f"{skill_name}/SKILL.md"
        if skill_entry in archive.namelist():
            skill_doc = archive.read(skill_entry).decode("utf-8-sig")
            validate_skill_document(
                skill_doc,
                skill_name,
                manifest,
                checks,
                "zip SKILL.md",
                lambda body: link_errors_set(body, available),
            )
        license_entry = f"{skill_name}/LICENSE"
        if license_entry in archive.namelist():
            checks.report("zip LICENSE 声明", license_errors(archive.read(license_entry), root, manifest, license_entry))
        checks.report(f"zip 条目名及解压正文隐私扫描（{len(words)} 个词）", zip_privacy_errors(archive, words))


def validate(target, root, manifest, checks, words, zip_path=None):
    if target == "skill":
        validate_skill(root, manifest, checks)
        if words:
            source = (root / manifest["source_dir"]).resolve()
            checks.report("skill 正文隐私扫描", scan_files(source, required_source_paths(source, manifest), words))
    elif target == "listing":
        validate_listing(root, manifest, checks)
    elif target == "repo":
        checks.report(f"repo 正文隐私扫描（{len(words)} 个词）", scan_files(root, repo_files(root), words))
        checks.report("repo Git 提交历史及元数据", git_history_errors(root, words))
    elif target == "zip":
        path = zip_path if zip_path is not None else root / manifest["output_zip"]
        validate_zip(root, path, manifest, checks, words)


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

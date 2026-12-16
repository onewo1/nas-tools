#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
版本号统一工具。

规则：version.py 里的 APP_VERSION 是唯一权威来源，其余文本里的版本号
（Dockerfile 头注释、README 当前版本与示例文件名、docker/readme.md 的镜像 tag 等）
都必须与它一致，不允许残留旧版本号。

用法：
    python scripts/bump_version.py 3.3.16      # 把当前版本整体升到 3.3.16
    python scripts/bump_version.py 3.3.16 -n   # 只显示会改什么（dry-run）
    python scripts/bump_version.py --check     # 一致性自检，不一致时退出码 1
    python scripts/bump_version.py             # 同 --check

CI 里可直接跑 --check，版本号不一致就会让构建失败。
"""

import argparse
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# 需要随版本升级一起改的文件（相对仓库根）。required=True 表示必须出现版本号。
MANAGED_FILES = [
    ("version.py", True),
    ("docker/Dockerfile", True),
    ("README.md", True),
    ("docker/readme.md", False),
    ("docker/compose.yml", False),
]

# 只校验、不允许写死版本号的文件（应使用 @VERSION@ 占位符或从 version.py 读取）
CHECK_ONLY_FILES = [
    "synology/INFO",
    "package/nas-tools.spec",
    ".github/workflows/build.yml",
    ".github/workflows/build-package.yml",
]

# 版本号可能出现的几种写法。第 2 组永远是版本号本身。
VERSION_PATTERNS = [
    # version.py: APP_VERSION = 'v3.3.15'
    re.compile(r"APP_VERSION\s*=\s*'v?(\d+\.\d+\.\d+)'"),
    # docker/Dockerfile: # NAStool 3.3.15 自建镜像
    re.compile(r"#\s*NAStool\s+v?(\d+\.\d+\.\d+)(?![0-9])"),
    # 文档里带 v 的写法：v3.3.15、nastools_macos_v3.3.15
    re.compile(r"(?<![0-9A-Za-z.])v(\d+\.\d+\.\d+)(?![0-9])"),
    # 镜像 tag 不带 v：nas-tools:3.3.15
    re.compile(r"nas-tools:v?(\d+\.\d+\.\d+)(?![0-9])"),
]

APP_VERSION_RE = re.compile(r"APP_VERSION\s*=\s*'v?(\d+\.\d+\.\d+)'")

# 递归扫描时要跳过的目录 / 文件
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", "out"}
SKIP_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".gif", ".ico", ".webp", ".bmp",
    ".woff", ".woff2", ".ttf", ".eot", ".otf",
    ".zip", ".gz", ".xz", ".tar", ".7z", ".rar",
    ".exe", ".so", ".dylib", ".dll", ".pyd", ".pyc", ".pyo",
    ".bin", ".db", ".sqlite", ".spk", ".whl",
}


def normalize(value: str) -> str:
    """接受 3.3.16 / v3.3.16，统一返回 3.3.16。"""
    value = value.strip()
    if value.startswith("v"):
        value = value[1:]
    if not re.fullmatch(r"\d+\.\d+\.\d+", value):
        raise SystemExit(f"版本号格式不合法：{value!r}（应为 3.3.16 或 v3.3.16）")
    return value


def read_text(path: Path) -> str:
    return path.read_bytes().decode("utf-8")


def write_text(path: Path, text: str) -> None:
    path.write_bytes(text.encode("utf-8"))


def repo_path(rel: str) -> Path:
    path = (REPO_ROOT / rel).resolve()
    try:
        path.relative_to(REPO_ROOT)
    except ValueError:
        raise SystemExit(f"非法路径：{rel}")
    return path


def get_current_version() -> str:
    path = REPO_ROOT / "version.py"
    if not path.exists():
        raise SystemExit("找不到 version.py")
    m = APP_VERSION_RE.search(read_text(path))
    if not m:
        raise SystemExit("version.py 里没有找到 APP_VERSION = 'vX.Y.Z'")
    return m.group(1)


def find_versions(text: str):
    """返回 [(行号, 版本号, 原始写法)]。"""
    hits = []
    seen = set()
    for line_no, line in enumerate(text.splitlines(), 1):
        for pat in VERSION_PATTERNS:
            for m in pat.finditer(line):
                key = (line_no, m.group(1))
                if key in seen:
                    continue
                seen.add(key)
                hits.append((line_no, m.group(1), m.group(0)))
    return hits


def replace_versions(text: str, old: str, new: str):
    """把 old 版本号替换成 new，保留各处原有写法，返回 (新文本, 替换次数)。"""
    total = 0
    for pat in VERSION_PATTERNS:
        def _sub(m):
            nonlocal total
            if m.group(1) != old:
                return m.group(0)
            total += 1
            return m.group(0).replace(old, new, 1)

        text = pat.sub(_sub, text)
    return text, total


# 第三方前端资源、脚本自身的示例文本，不参与版本号扫描
SKIP_PREFIXES = (
    "web/static/",
    "web/templates/",
    "scripts/bump_version.py",
)


def iter_text_files():
    for p in REPO_ROOT.rglob("*"):
        if not p.is_file():
            continue
        rel = p.relative_to(REPO_ROOT).as_posix()
        if any(part in SKIP_DIRS for part in p.relative_to(REPO_ROOT).parts[:-1]):
            continue
        if rel.startswith(SKIP_PREFIXES):
            continue
        if p.suffix.lower() in SKIP_SUFFIXES:
            continue
        try:
            if p.stat().st_size > 4 * 1024 * 1024:
                continue
        except OSError:
            continue
        yield rel, p


def do_bump(new: str, dry_run: bool) -> int:
    old = get_current_version()
    if old == new:
        print(f"当前版本已经是 {new}，无需修改。")
        return 0

    print(f"版本号：{old} -> {new}{'（预览）' if dry_run else ''}\n")
    changed_files = 0
    total = 0

    for rel, required in MANAGED_FILES:
        path = repo_path(rel)
        if not path.exists():
            print(f"  [跳过] {rel}（文件不存在）")
            continue
        text = read_text(path)
        new_text, count = replace_versions(text, old, new)
        if count == 0:
            if required:
                print(f"  [警告] {rel} 里没有找到 {old}，请人工确认")
            continue
        changed_files += 1
        total += count
        print(f"  [{'预览' if dry_run else '改写'}] {rel}：{count} 处")
        if not dry_run:
            write_text(path, new_text)

    print(f"\n共 {changed_files} 个文件、{total} 处 -> {new}")

    stale = [
        (rel, line_no, ver)
        for rel, line_no, ver in scan_all()
        if ver != old and ver != new
    ]
    if stale:
        print("\n注意：以下位置存在与本项目无关的版本号（未自动改动，供人工判断）：")
        for rel, line_no, ver in stale[:20]:
            print(f"  {rel}:{line_no}  {ver}")
        if len(stale) > 20:
            print(f"  ... 共 {len(stale)} 处")

    if not dry_run:
        print(f'\n下一步：git add -A && git commit -m "chore: 版本号提升到 v{new}" && git push')
        print("推送后 CI 会自动同步镜像 tag、六平台产物文件名、SPK 版本与 Release。")
    return 0


def scan_all():
    """扫描全仓文本文件里符合本项目写法规则的版本号。"""
    found = []
    for rel, path in iter_text_files():
        try:
            text = read_text(path)
        except (UnicodeDecodeError, OSError):
            continue
        for line_no, ver, _raw in find_versions(text):
            found.append((rel, line_no, ver))
    return found


def do_check() -> int:
    current = get_current_version()
    print(f"version.py 中的版本：v{current}\n")

    problems = []

    for rel, required in MANAGED_FILES:
        path = repo_path(rel)
        if not path.exists():
            if required:
                problems.append(f"{rel}: 文件不存在")
            continue
        hits = find_versions(read_text(path))
        if not hits:
            if required:
                problems.append(f"{rel}: 未找到版本号（预期出现 v{current}）")
                print(f"  ✗ {rel}：无版本号")
            else:
                print(f"  - {rel}：未出现版本号（可选）")
            continue
        bad = [(n, v) for n, v, _ in hits if v != current]
        if bad:
            for n, v in bad:
                problems.append(f"{rel}:{n} 版本号 {v} 与 version.py 的 v{current} 不一致")
                print(f"  ✗ {rel}:{n}  {v}")
        else:
            print(f"  ✓ {rel}：{len(hits)} 处 = v{current}")

    for rel in CHECK_ONLY_FILES:
        path = repo_path(rel)
        if not path.exists():
            continue
        hits = find_versions(read_text(path))
        if hits:
            for n, v, raw in hits:
                problems.append(f"{rel}:{n} 写死了版本号 {v}（应使用 @VERSION@ 或从 version.py 读取）")
                print(f"  ✗ {rel}:{n}  {raw}（不该写死）")
        else:
            print(f"  ✓ {rel}：无写死版本号")

    managed = {rel for rel, _ in MANAGED_FILES} | set(CHECK_ONLY_FILES)
    others = [(rel, n, v) for rel, n, v in scan_all() if rel not in managed and v != current]
    if others:
        print("\n其他位置的版本号（不参与自动替换，供人工判断）：")
        for rel, n, v in others[:20]:
            print(f"  · {rel}:{n}  {v}")
        if len(others) > 20:
            print(f"  ... 共 {len(others)} 处")

    print()
    if problems:
        print(f"一致性检查失败：{len(problems)} 个问题")
        return 1
    print(f"一致性检查通过：受管文件版本号统一为 v{current}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="统一仓库内所有版本号（以 version.py 为唯一权威来源）"
    )
    parser.add_argument("version", nargs="?", help="目标版本，如 3.3.16 或 v3.3.16")
    parser.add_argument("-n", "--dry-run", action="store_true", help="只显示改动，不写文件")
    parser.add_argument("--check", action="store_true", help="只做一致性检查，不一致时退出码 1")
    args = parser.parse_args()

    if args.version:
        return do_bump(normalize(args.version), args.dry_run)
    return do_check()


if __name__ == "__main__":
    sys.exit(main())

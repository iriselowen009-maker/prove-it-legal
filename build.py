"""把 src/ 构建成可分发的 Prove It 安装包。

用法：python build.py

产出（都在 dist/ 下）：
- prove-it-quick/、prove-it-deep/：两个自足的技能文件夹，共用的参考文件已复制进各自的 references/；
- prove-it-quick.skill、prove-it-deep.skill：单个技能的压缩包，可上传到 claude.ai；
- Prove-It-<版本>.zip：两个技能文件夹加使用说明，发给别人用这一个。

构建时做三项检查，任何一项不通过都不出包：
1. 技能格式：只有一个 SKILL.md，名称、描述合规；
2. 链接：Markdown 链接和反引号里写的包内路径都能找到；
3. 隐私：不含 隐私词.txt 里列的词、本机用户路径和电子邮箱。
"""
import re
import shutil
import sys
import zipfile
from pathlib import Path

VERSION = "2026.12.08"
SKILLS = ["prove-it-quick", "prove-it-deep"]
ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
SHARED = SRC / "shared" / "references"
DIST = ROOT / "dist"
README = SRC / "使用说明.md"
PRIVATE_WORDS = ROOT / "隐私词.txt"

EXCLUDE_DIRS = {"evals", "__pycache__", ".git"}
EXCLUDE_FILES = {".DS_Store", "Thumbs.db"}
ALLOWED_KEYS = {"name", "description", "license", "allowed-tools", "metadata", "compatibility"}
TEXT_SUFFIXES = {".md", ".py", ".yaml", ".yml", ".txt", ".json"}

LINK_RE = re.compile(r"\]\(([^)\s]+)\)")
CODE_PATH_RE = re.compile(r"`((?:references|assets|scripts|agents)/[^`\s]+)`")
USER_PATH_RE = re.compile(r"[A-Za-z]:\\Users\\(?!<用户名>)[^\\\s`]+", re.I)
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")


def copy_skill(name: str) -> Path:
    out = DIST / name
    shutil.copytree(
        SRC / name, out,
        ignore=lambda d, names: [n for n in names
                                 if n in EXCLUDE_DIRS or n in EXCLUDE_FILES or n.endswith(".pyc")],
    )
    refs = out / "references"
    refs.mkdir(exist_ok=True)
    for f in SHARED.iterdir():
        target = refs / f.name
        if target.exists():
            raise SystemExit(f"{name}: references/{f.name} 与共用文件同名")
        shutil.copy2(f, target)
    return out


def frontmatter(text: str) -> dict:
    if not text.startswith("---\n"):
        raise ValueError("SKILL.md 没有以 --- 开头的头部")
    end = text.find("\n---", 4)
    if end < 0:
        raise ValueError("SKILL.md 头部没有结束的 ---")
    data = {}
    for line in text[4:end].splitlines():
        if not line.strip():
            continue
        if line.startswith((" ", "\t")):
            continue  # metadata 等嵌套项
        key, sep, value = line.partition(":")
        if not sep:
            raise ValueError(f"头部这一行不是 键: 值 —— {line}")
        data[key.strip()] = value.strip()
    return data


def check_skill(pkg: Path) -> list:
    errors = []
    name = pkg.name
    skill_mds = list(pkg.rglob("SKILL.md"))
    if len(skill_mds) != 1:
        errors.append(f"SKILL.md 应只有一个，现有 {len(skill_mds)} 个")
    try:
        fm = frontmatter((pkg / "SKILL.md").read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return errors + [str(e)]
    extra = set(fm) - ALLOWED_KEYS
    if extra:
        errors.append(f"头部有不允许的键：{', '.join(sorted(extra))}")
    if fm.get("name") != name:
        errors.append(f"name 应为 {name}，现为 {fm.get('name')}")
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name) or len(name) > 64:
        errors.append("name 须为小写字母、数字和连字符，最长 64")
    desc = fm.get("description", "")
    if not desc:
        errors.append("缺少 description")
    if len(desc) > 1024:
        errors.append(f"description 有 {len(desc)} 字，超过 1024")
    if "<" in desc or ">" in desc:
        errors.append("description 不能含 < 或 >")
    if not desc.startswith(("'", '"')) and (": " in desc or " #" in desc):
        errors.append("description 未加引号，又含有 ': ' 或 ' #'，YAML 会解析错")

    for md in pkg.rglob("*.md"):
        text = md.read_text(encoding="utf-8")
        rel = md.relative_to(pkg).as_posix()
        for target in LINK_RE.findall(text):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            path = (md.parent / target.split("#")[0]).resolve()
            if not path.exists():
                errors.append(f"{rel}：链接找不到 {target}")
            elif pkg.resolve() not in path.parents:
                errors.append(f"{rel}：链接指到包外 {target}")
        for target in CODE_PATH_RE.findall(text):
            if any(ch in target for ch in "<>*"):
                continue
            if not (pkg / target).exists():
                errors.append(f"{rel}：写到的 {target} 在包里不存在")
    return errors


def private_words() -> list:
    if not PRIVATE_WORDS.exists():
        return []
    return [w.strip() for w in PRIVATE_WORDS.read_text(encoding="utf-8").splitlines()
            if w.strip() and not w.startswith("#")]


def check_privacy(paths: list) -> list:
    words = private_words()
    hits = []
    for base in paths:
        files = [base] if base.is_file() else [f for f in base.rglob("*") if f.is_file()]
        for f in files:
            label = f.relative_to(DIST).as_posix() if DIST in f.parents else f.name
            for w in words:
                if w in f.name:
                    hits.append(f"{label}：文件名含 {w}")
            if f.suffix.lower() not in TEXT_SUFFIXES:
                continue
            text = f.read_text(encoding="utf-8")
            for w in words:
                if w in text:
                    hits.append(f"{label}：含 {w}")
            for m in USER_PATH_RE.findall(text):
                hits.append(f"{label}：含本机路径 {m}")
            for m in EMAIL_RE.findall(text):
                hits.append(f"{label}：含邮箱 {m}")
    return hits


def zip_dir(folder: Path, zf: zipfile.ZipFile, prefix: str) -> None:
    for f in sorted(folder.rglob("*")):
        if f.is_file():
            zf.write(f, f"{prefix}/{f.relative_to(folder).as_posix()}")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if DIST.exists():
        shutil.rmtree(DIST)
    DIST.mkdir()

    packages = [copy_skill(n) for n in SKILLS]
    shutil.copy2(README, DIST / README.name)

    problems = []
    for pkg in packages:
        problems += [f"{pkg.name}：{e}" for e in check_skill(pkg)]
    problems += check_privacy(packages + [DIST / README.name])
    if not private_words():
        print("提示：没有 隐私词.txt 或其中无词，只查了本机路径和邮箱。")
    if problems:
        print("检查未通过，不出包：")
        for p in problems:
            print("  -", p)
        return 1

    for pkg in packages:
        with zipfile.ZipFile(DIST / f"{pkg.name}.skill", "w", zipfile.ZIP_DEFLATED) as zf:
            zip_dir(pkg, zf, pkg.name)
    bundle = DIST / f"Prove-It-{VERSION}.zip"
    with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED) as zf:
        for pkg in packages:
            zip_dir(pkg, zf, pkg.name)
        zf.write(DIST / README.name, README.name)

    print(f"构建完成，版本 {VERSION}：")
    for f in sorted(DIST.iterdir()):
        if f.is_file():
            print(f"  {f.name}  {f.stat().st_size:,} 字节")
    return 0


if __name__ == "__main__":
    sys.exit(main())

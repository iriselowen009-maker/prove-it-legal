"""取下一个结论编号，并检查结论库的编号是否重复、索引是否缺漏。

用法：
    python next_id.py [结论库目录]
    不给目录时用 ~/.prove-it/结论库（目录不存在时自动建立，并建空索引）。

输出：
    第一行是下一个编号，格式 PI-年月日-两位序号，如 PI-20261208-01。
    编号按当天已有的最大序号加一；文件名和索引中出现过的编号都算"已用"，
    所以撤回、被替代、文件被误删的编号都不会再次使用。
    发现同一编号对应多个文件、或者文件未登记进索引的，另起一行报告，退出码为1。
"""
import datetime
import re
import sys
from pathlib import Path

ID_RE = re.compile(r"PI-(\d{8})-(\d{2,})")
INDEX_HEAD = "# 结论库索引\n\n每条一行：编号　问题简称——结论一句话（确认日期）。编号只增不减，撤回、被替代的也保留。\n\n"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    base = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / ".prove-it" / "结论库"
    base.mkdir(parents=True, exist_ok=True)
    index = base / "索引.md"
    if not index.exists():
        index.write_text(INDEX_HEAD, encoding="utf-8")

    files: dict[str, list[str]] = {}
    for f in base.glob("PI-*.md"):
        m = ID_RE.match(f.name)
        if m:
            files.setdefault(m.group(0), []).append(f.name)
    listed = set(m.group(0) for m in ID_RE.finditer(index.read_text(encoding="utf-8")))

    today = datetime.date.today().strftime("%Y%m%d")
    used_today = [int(i.split("-")[2]) for i in set(files) | listed if i.split("-")[1] == today]
    print(f"PI-{today}-{max(used_today, default=0) + 1:02d}")

    problems = []
    for i, names in sorted(files.items()):
        if len(names) > 1:
            problems.append(f"编号重复：{i} 对应 {len(names)} 个文件：{'、'.join(names)}")
    for i in sorted(set(files) - listed):
        problems.append(f"索引缺漏：{i} 有文件，索引中没有")
    for p in problems:
        print(p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

"""阻止把任务产物写进安装目录。"""
import sys
from pathlib import Path


def output_path(path):
    dest = Path(path).resolve()
    package = Path(__file__).resolve().parents[1]
    if package.parent.name == "skills" and (package.parents[1] / ".codebuddy-plugin").is_dir():
        package = package.parents[1]
    if dest.is_relative_to(package) or any((p / "SKILL.md").is_file() for p in dest.parents):
        print(f"[BLOCK] 请把任务输出放到项目目录：{dest}", file=sys.stderr)
        sys.exit(2)
    return dest


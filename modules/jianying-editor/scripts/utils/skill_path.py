import os
from typing import List, Optional, Tuple


def resolve_skill_root(start_dir: str) -> Tuple[Optional[str], List[str]]:
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    found = os.path.isfile(os.path.join(root, "scripts", "jy_wrapper.py"))
    return (root if found else None), [root]


def ensure_skill_scripts_on_path(start_dir: str) -> str:
    """
    Resolve skill root and prepend its scripts path to sys.path.
    Raises ImportError with tried paths when not found.
    """
    import sys

    root, attempted = resolve_skill_root(start_dir)
    if not root:
        msg = "Could not find jianying-editor skill root.\nTried:\n- " + "\n- ".join(attempted)
        raise ImportError(msg)

    scripts_dir = os.path.join(root, "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    return root

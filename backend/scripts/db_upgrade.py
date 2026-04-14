"""将数据库升级到最新 Alembic revision（可从仓库任意目录执行）。"""

from __future__ import annotations

import sys
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.db.bootstrap import upgrade_database_to_head


def main() -> None:
    upgrade_database_to_head()


if __name__ == "__main__":
    main()

"""极小的 .env 加载器(零依赖)。

只解析 ``KEY=VALUE`` 行,忽略空行与 ``#`` 注释,可选剥除引号。
**默认不覆盖**已存在的环境变量(真实环境变量优先于 .env)。

刻意不在 `load_llm_settings_from_env` 内部自动调用 —— 那会让单测受工作目录里的
.env 干扰。改由入口(smoketest / cli)显式调用,保持配置加载纯净、测试可控。
"""
from __future__ import annotations

import os
from pathlib import Path


def load_dotenv(path: str | Path = ".env", override: bool = False) -> bool:
    """把 .env 里的键值读进 os.environ。文件不存在则静默跳过,返回是否加载。"""
    p = Path(path)
    if not p.exists():
        return False
    for raw in p.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip()
        # 剥一层成对引号
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
            val = val[1:-1]
        if override or key not in os.environ:
            os.environ[key] = val
    return True

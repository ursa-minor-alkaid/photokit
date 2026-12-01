# -*- coding: utf-8 -*-
"""自检入口：调用 tests/e2e.py 中的端到端检查。

直接执行本文件与 ``python -m tests.e2e`` 等价，均支持 ``--keep`` 和
``--workdir`` 参数。
"""

from tests.e2e import main

if __name__ == "__main__":
    main()

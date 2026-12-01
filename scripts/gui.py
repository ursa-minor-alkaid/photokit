# -*- coding: utf-8 -*-
"""带控制台的图形界面入口，便于查看启动与运行错误。

直接执行脚本时先把项目根目录加入导入路径，无需提前安装本地包。
"""

if __name__ == "__main__":
    from _bootstrap import ensure_sys_path

    ensure_sys_path()

    from photokit.gui.app import main

    raise SystemExit(main())

# -*- coding: utf-8 -*-
"""两处界面细节的回归：

1. 侧栏三大类**不带「所有」**（用户要求：「把所有人物、所有武器、
   所有物品去掉所有两个字」）
2. 设置页「扫码登录」按钮和左侧文字列**对齐**（用户报「位置有点不对劲」）

## 为什么第 2 条要测

原来的写法是整行 `Row` 用 `anchors.verticalCenter` 垂直居中。
左侧文字列有两行（「未登录」12px + 「扫码登录后即可…」10px，共约 26px），
按钮 30px —— 两个不同高度的块共用一条中线，按钮就比文字低了一截，
看着像悬空。

现在按钮锚到 `biliWhoCol.verticalCenter`（文字列的块中心），
两者视觉上齐平。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from guard import protect_user_data  # noqa: E402

protect_user_data(verbose=False)

from app import mods as M  # noqa: E402

FAILS: list[str] = []


def check(name, ok, extra=""):
    print(("  ok   " if ok else "  FAIL ") + name + (("  " + str(extra)) if extra else ""))
    if not ok:
        FAILS.append(name)


def main() -> int:
    # ---------------------------------------------------- 1. 分类名
    print("=== 1. 三大类不带「所有」 ===")
    labels = dict((k, v) for k, v, _g in M.CATEGORY_DEFS)
    check("survivor 叫「人物」", labels.get("survivor") == "人物",
          labels.get("survivor"))
    check("weapon 叫「武器」", labels.get("weapon") == "武器",
          labels.get("weapon"))
    check("item 叫「物品」", labels.get("item") == "物品",
          labels.get("item"))
    check("★ 三个都在 main 分组",
          all(g == "main" for k, _v, g in M.CATEGORY_DEFS
              if k in ("survivor", "weapon", "item")))
    check("★ 没有哪个分类名还带「所有」",
          not any("所有" in v for _k, v, _g in M.CATEGORY_DEFS),
          [v for _k, v, _g in M.CATEGORY_DEFS if "所有" in v])

    # 短名表也要对上（卡片上用）
    check("短名表一致（人物）",
          M.CATEGORY_SHORT_LABELS.get("survivor") == "人物",
          M.CATEGORY_SHORT_LABELS.get("survivor"))
    check("短名表一致（武器）",
          M.CATEGORY_SHORT_LABELS.get("weapon") == "武器",
          M.CATEGORY_SHORT_LABELS.get("weapon"))
    check("短名表一致（物品）",
          M.CATEGORY_SHORT_LABELS.get("item") == "物品",
          M.CATEGORY_SHORT_LABELS.get("item"))

    # ---------------------------------------------------- 2. 扫码按钮对齐
    print("=== 2. 扫码登录按钮与文字列对齐 ===")
    main_qml = open(os.path.join(ROOT, "qml", "Main.qml"), encoding="utf-8").read()
    code = "\n".join(ln for ln in main_qml.splitlines()
                     if not ln.strip().startswith("//"))

    check("左右两列都锚到文字列的中心",
          code.count("anchors.verticalCenter: biliWhoCol.verticalCenter") == 3,
          code.count("anchors.verticalCenter: biliWhoCol.verticalCenter"))
    check("★ 不再用整行中线（那会让按钮偏低）",
          "anchors.verticalCenter: parent.verticalCenter\n"
          "                                anchors.verticalCenterOffset: "
          not in code)
    # 三颗按钮都在
    for name in ("biliLoginBtn", "biliSwitchBtn", "biliLogoutBtn"):
        check(f"有 {name}", f'objectName: "{name}"' in main_qml)

    # ---------------------------------------------------- 3. 侧栏渲染
    print("=== 3. 侧栏按新标签渲染（不写死旧文案）===")
    mp = open(os.path.join(ROOT, "qml", "components", "ModPanel.qml"),
              encoding="utf-8").read()
    mp_code = "\n".join(ln for ln in mp.splitlines()
                        if not ln.strip().startswith("//"))
    check("★ ModPanel 里没有写死「所有人物」", "所有人物" not in mp_code)
    check("侧栏标签来自后端（qCatGroups）", "qCatGroups" in mp_code)

    print()
    if FAILS:
        print(f"失败 {len(FAILS)} 项：{FAILS}")
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())

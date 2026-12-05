# -*- coding: utf-8 -*-
"""实体名字数据的回归（`catTags` 接口已按用户要求删除，这里测留下来的部分）。

## 背景（重要，别再被误导）

v1.0.3 曾经有一版「二级标签」：侧栏选大类后，卡片区上方出一排具体名字
（幸存者 Coach/Ellis…、手枪 9mm/马格南…），点名字再细筛。

用户看完说：
  · 「去掉什么具体哪个，改成分组形式」→ 改成按组展示
  · 又说「位置有点不好看」「还是有点拥挤」→ 挪位置、改换行
  · 最后「去除掉所有人物所有武器所有物品里面的二级分类」→ **整套删掉**

所以 `setCatTag` / `catTag` / `catTags` 这三个接口**已经不存在了**，
侧栏现在只有大类（人物 / 武器 / 物品 + 其他分组），和创意工坊一个样子。

## 本测试盯什么（只测还活着的部分）

1. `entity_tags()` 能从实体识别结果里取出具体名字
2. `tag_group()` 把名字归到正确的分组
3. 分组声明完整（三大类都有）
4. **MOD 记录里仍然带具体名字**（详情面板还用它显示「替换了什么」）
5. 归进三大类的必须配得上具体名字（不能有点进去啥都说不出的）
6. 手动改分类后名字不会凭空消失
7. 源码断言：旧接口确实清干净了、QML 里没有残留标签带
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

from guard import protect_user_data  # noqa: E402

protect_user_data(verbose=False)

from app import entity_detect as ED  # noqa: E402
from app import mods as M  # noqa: E402
import app.modmanager as MM  # noqa: E402

FAILS: list[str] = []


def check(name, ok, extra=""):
    print(("  ok   " if ok else "  FAIL ") + name + (("  " + str(extra)) if extra else ""))
    if not ok:
        FAILS.append(name)


def main() -> int:
    # ------------------------------------------------------------ 1. 取具体名字
    print("=== 1. entity_tags 能取出具体名字 ===")
    hit = ED.detect_models(["models/survivors/survivor_coach.mdl"])
    check("幸存者 → Coach", M.entity_tags("survivor", hit) == ["Coach"],
          M.entity_tags("survivor", hit))

    hit = ED.detect_models(["models/infected/charger.mdl"])
    check("特感 → Charger", "Charger" in M.entity_tags("survivor", hit),
          M.entity_tags("survivor", hit))

    hit = ED.detect_models(["models/w_models/weapons/w_rifle_ak47.mdl"])
    check("武器 → AK-47 突击步枪",
          "AK-47 突击步枪" in M.entity_tags("weapon", hit),
          M.entity_tags("weapon", hit))

    hit = ED.detect_models(["models/v_models/v_medkit.mdl"])
    check("物品 → 医疗包", "医疗包" in M.entity_tags("item", hit),
          M.entity_tags("item", hit))

    # ------------------------------------------------------------ 2. 分组归属
    print("=== 2. tag_group 分组正确 ===")
    for cat, name, want in (
        ("survivor", "Coach", "幸存者"),
        ("survivor", "Zoey", "幸存者"),
        ("survivor", "Hunter", "特殊感染者"),
        ("survivor", "Tank", "特殊感染者"),
        ("survivor", "普通感染者", "普通感染者"),
        ("weapon", "9mm 手枪", "手枪"),
        ("weapon", "UZI 冲锋枪", "冲锋枪"),
        ("weapon", "SPAS-12 霰弹枪", "霰弹枪"),
        ("weapon", "AK-47 突击步枪", "步枪"),
        ("weapon", "AWP 狙击枪", "狙击枪"),
        ("weapon", "消防斧", "近战"),
        ("weapon", "燃烧瓶", "投掷"),
        ("weapon", "M60 机枪", "重型"),
        ("item", "医疗包", "医疗"),
        ("item", "燃烧弹药包", "弹药"),
        ("item", "氧气瓶", "场景道具"),
    ):
        got = ED.tag_group(cat, name)
        check(f"{name:18s} → {want}", got == want, got)

    # ------------------------------------------------------- 3. 分组声明完整
    print("=== 3. 三个大类都有分组声明 ===")
    for cat in ("survivor", "weapon", "item"):
        groups = ED.TAG_GROUPS.get(cat) or []
        check(f"{cat} 有分组", len(groups) > 0, str([g for g, _ in groups]))
    check("人物分组含幸存者/特感",
          [g for g, _ in ED.TAG_GROUPS["survivor"]][:2] == ["幸存者", "特殊感染者"],
          str([g for g, _ in ED.TAG_GROUPS["survivor"]]))
    check("武器分组含近战",
          "近战" in [g for g, _ in ED.TAG_GROUPS["weapon"]],
          str([g for g, _ in ED.TAG_GROUPS["weapon"]]))

    # ------------------------------------------ 4. 真实数据：名字仍在、能自洽
    print("=== 4. 真实 101 个 MOD：名字仍在、分类自洽 ===")
    mgr = MM.ModManager()
    addons = r"E:\SteamLibrary\steamapps\common\Left 4 Dead 2\left4dead2\addons"
    if not os.path.isdir(addons):
        print("  [skip] 这台机器没有 L4D2 addons 目录")
    else:
        mgr.setAddonsDir(addons, quiet=True)
        mgr._scan_worker()
        mods = mgr._all_local or []
        print(f"  扫到 {len(mods)} 个 MOD")

        # 4a. 具体名字还在（详情面板要用）
        with_names = [m for m in mods if (m.get("catTags") or [])]
        check("有具体名字的 MOD 还在", len(with_names) > 0,
              f"{len(with_names)} / {len(mods)}")

        # 4b. 名字必须落在自己大类应有的分组里
        bad_group = []
        for m in with_names:
            cat = m.get("category")
            if cat not in ("survivor", "weapon", "item"):
                continue
            allowed = [g for g, _ in ED.TAG_GROUPS.get(cat, [])]
            for t in m["catTags"]:
                g = ED.tag_group(cat, t)
                if g not in allowed and g != "其它人物" and g != "其它":
                    bad_group.append((m.get("name"), cat, t, g))
        check("名字都归在合法分组里", not bad_group, str(bad_group[:3]))

        # 4c. 归进三大类的，必须配得上具体名字
        bad = [m for m in mods
               if m.get("category") in ("survivor", "weapon", "item")
               and not (m.get("catTags") or [])]
        check("没有「进了三大类却没有名字」的条目", not bad,
              f"{len(bad)} 个，例：{[str(m.get('name'))[:20] for m in bad[:3]]}")

        # 4d. 手动改分类后名字不丢
        sample = next((m for m in mods
                       if (m.get("catTags") or [])
                       and m.get("category") in ("survivor", "weapon", "item")),
                      None)
        if sample is not None:
            old_tags = list(sample.get("catTags") or [])
            target = "survivor" if sample.get("category") == "weapon" else "weapon"
            mgr.setModCategory(sample["path"], target)
            now = mgr._find_mod(sample["path"])
            check(f"改成「{target}」后名字还在", bool(now.get("catTags")),
                  f"{old_tags} -> {now.get('catTags')}")
            mgr.clearModCategory(sample["path"])
            back = mgr._find_mod(sample["path"])
            check("恢复后分类回到自动值",
                  back.get("category") == sample.get("categoryAuto"),
                  f"{back.get('category')} vs {sample.get('categoryAuto')}")
        else:
            print("  [skip] 没有可测样本")

    # ------------------------------------------------------- 5. 源码断言
    print("=== 5. 源码断言：旧接口与旧界面都清干净了 ===")
    src = open(os.path.join(ROOT, "app", "modmanager.py"), encoding="utf-8").read()
    check("没有 catTag 属性", "def catTag" not in src)
    check("没有 setCatTag 槽", "def setCatTag" not in src)
    check("没有 catTags 属性", "def catTags" not in src)
    # ★ `_cat_tag` 现在是**别的用途**：侧栏具体项筛选（「重复Tank」/「M16」）。
    #   当年那次删除是删「二级标签带」那套 UI + 接口，不是禁止这个字段名。
    #   所以这里改成检查「新用途存在且旧接口不在」。
    check("★ 具体项筛选字段存在（新用途）", "_cat_tag" in src)
    check("★ 旧的二级标签接口确实没了", "def catTags" not in src)

    qml = open(os.path.join(ROOT, "qml", "components", "ModPanel.qml"),
               encoding="utf-8").read()
    code = "\n".join(ln for ln in qml.splitlines()
                     if not ln.strip().startswith("//"))
    check("QML 里没有标签带对象", "modCatTagBar" not in code)
    check("QML 不再调 setCatTag", "setCatTag" not in code)
    check("QML 有按组渲染的分类树", "qCatGroups" in code)

    print()
    if FAILS:
        print(f"失败 {len(FAILS)} 项：{FAILS}")
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())

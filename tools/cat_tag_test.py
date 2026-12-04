# -*- coding: utf-8 -*-
"""二级标签（具体名字 + 分组）的回归。

## 用户要什么

不是笼统的「人物 / 武器 / 物品」，而是**具体名字**：
Coach、Hunter、AK-47 突击步枪、消防斧、医疗包……

并且「改成分组形式」——不要「具体是谁 / 具体哪把」这种口语标题，
而是正经分组：幸存者 / 特殊感染者 / 手枪 / 近战 / 医疗…

## 本测试盯什么

1. `entity_tags()` 能从实体识别结果里取出具体名字
2. `tag_group()` 把名字归到正确的分组
3. `catTags` 按分组返回、组内按数量排序
4. 只列**真实出现过**的名字（不许出现 0 个的死标签）
5. 点标签能筛、再点一次能取消
6. 换大类时二级标签自动清空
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

    # ------------------------------------------- 4. catTags 真的按分组返回
    print("=== 4. catTags 按分组返回（真跑一次扫描）===")
    mgr = MM.ModManager()
    addons = r"E:\SteamLibrary\steamapps\common\Left 4 Dead 2\left4dead2\addons"
    if os.path.isdir(addons):
        mgr.setAddonsDir(addons, quiet=True)
        mgr._scan_worker()
        for cat in ("survivor", "weapon", "item"):
            mgr.setCategory(cat)
            groups = mgr.catTags
            if cat == "item" and not groups:
                print(f"  [skip] {cat} 没有可识别的名字")
                continue
            check(f"{cat} 返回的是分组结构", bool(groups)
                  and all("group" in g and "items" in g for g in groups),
                  str([g.get("group") for g in groups]))
            # 组内必须按数量降序
            ok_sorted = all(
                [i["count"] for i in g["items"]]
                == sorted([i["count"] for i in g["items"]], reverse=True)
                for g in groups)
            check(f"{cat} 组内按数量降序", ok_sorted)
            # 不许有空分组（0 个名字的组不该出现）
            check(f"{cat} 没有空分组",
                  all(len(g["items"]) > 0 for g in groups),
                  str([(g["group"], len(g["items"])) for g in groups]))
            # 所有名字都必须非空
            check(f"{cat} 名字都非空",
                  all(str(i["tag"]).strip() for g in groups
                      for i in g["items"]))

        # ------------------------------------------------- 5. 点标签能筛
        print("=== 5. 点标签筛选 / 再点取消 ===")
        mgr.setCategory("survivor")
        groups = mgr.catTags
        if groups and groups[0]["items"]:
            tag = groups[0]["items"][0]["tag"]
            before = mgr.allModel.rowCount()
            mgr.setCatTag(tag)
            after = mgr.allModel.rowCount()
            check(f"点「{tag}」后列表变小", after <= before, f"{before} → {after}")
            check("qCatTag 记下了", mgr.catTag == tag, mgr.catTag)
            mgr.setCatTag(tag)
            check("再点一次取消", mgr.catTag == "", mgr.catTag)
            check("取消后列表恢复", mgr.allModel.rowCount() == before,
                  f"{before} vs {mgr.allModel.rowCount()}")
        else:
            print("  [skip] 没有标签可点")

        # ------------------------------------- 6. 换大类要清掉二级标签
        print("=== 6. 换大类时二级标签自动清空 ===")
        mgr.setCategory("survivor")
        if mgr.catTags and mgr.catTags[0]["items"]:
            mgr.setCatTag(mgr.catTags[0]["items"][0]["tag"])
            mgr.setCategory("weapon")
            check("换成武器后二级标签清空", mgr.catTag == "", mgr.catTag)

        # ---------------------------------- 6b. 三大类必须配得上具体名字
        print("=== 6b. 归进三大类的，必须说得出具体名字 ===")
        # 这条是收工前体检发现的真问题：工坊 tag 写着 Melee/Items，
        # 于是被判成「武器」，但 VPK 里根本读不出是哪把 ——
        # 点进「所有武器」能看到它，却一个名字都没有。
        bad = [m for m in (mgr._all_local or [])
               if m.get("category") in ("survivor", "weapon", "item")
               and not (m.get("catTags") or [])]
        check("没有「进了三大类却没有名字」的条目",
              not bad,
              f"{len(bad)} 个，例：{[str(m.get('name'))[:20] for m in bad[:3]]}")

        # ------------------------- 6c. 手动改分类：标签不能被清空
        print("=== 6c. 手动改分类后，标签不会凭空消失 ===")
        # 曾经的 bug：把一条「只有武器实体」的 MOD 手动改成「人物」时，
        # entity_tags('survivor', …) 算出空列表 → 覆盖成 [] →
        # 它成了「归在人物里、却没有任何名字」的孤儿。
        sample = next((m for m in (mgr._all_local or [])
                       if (m.get("catTags") or [])
                       and m.get("category") in ("survivor", "weapon", "item")),
                      None)
        if sample is not None:
            old_tags = list(sample.get("catTags") or [])
            # 故意改到一个「算不出名字」的大类：拿武器样本改人物
            target = "survivor" if sample.get("category") == "weapon" else "weapon"
            mgr.setModCategory(sample["path"], target)
            now = mgr._find_mod(sample["path"])
            check(f"改成「{target}」后标签还在", bool(now.get("catTags")),
                  f"{old_tags} -> {now.get('catTags')}")
            exact = now.get("category")
            mgr.clearModCategory(sample["path"])
            back2 = mgr._find_mod(sample["path"])
            check("恢复后分类回到自动值",
                  back2.get("category") == sample.get("categoryAuto"),
                  f"{exact} -> {back2.get('category')}")
        else:
            print("  [skip] 没有可测样本")
    else:
        print("  [skip] 这台机器没有 L4D2 addons 目录")

    # ------------------------------------------------------- 7. 源码断言
    print("=== 7. 源码断言 ===")
    qml = open(os.path.join(ROOT, "qml", "components", "ModPanel.qml"),
               encoding="utf-8").read()
    # 只查**代码行**（去掉注释行）里有没有那些口语标题 ——
    # 注释里提到「不再有具体是谁」是在说明历史，不算违规。
    code_lines = [ln for ln in qml.splitlines()
                  if not ln.strip().startswith("//")]
    code = "\n".join(code_lines)
    check("QML 代码里没有「具体是谁」这种口语标题", "具体是谁" not in code)
    check("QML 代码里没有「具体哪把」", "具体哪把" not in code)
    check("QML 按 group 渲染", "modelData.group" in code)

    print()
    if FAILS:
        print(f"失败 {len(FAILS)} 项：{FAILS}")
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())

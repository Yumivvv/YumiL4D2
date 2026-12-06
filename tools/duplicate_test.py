# -*- coding: utf-8 -*-
"""「重复替换」的回归。

## 用户要什么

> MOD管理器添加一个在状态查看重复MOD的功能，比如两个都是一个枪一个角色什么的，
> 除了地图脚本HUD、L4N等等这种不用重复的以外

## 判据

**两个 MOD 替换了同一个具体实体**（同一把枪 / 同一个角色 / 同一件物品）。

为什么这算「重复」：L4D2 里同一个 `models/weapons/w_katana.mdl` 只会加载一份 ——
装了两个替换武士刀的 MOD，实际生效的是 `addonlist.txt` 里排序靠后的那个，
另一个白装了。这才是用户真正想找出来的东西。

为什么地图 / 脚本 / HUD / L4N 不算：它们**本来就可以共存**。
装三张地图、两个 HUD、一堆脚本都没问题，把它们算成「重复」是纯噪音。
（用户原话：「除了地图脚本HUD、L4N等等这种不用重复的以外」）

## 本测试盯什么

1. 只统计 survivor / weapon / item 三类，其余分类不参与
2. 真冲突能被找出来（同一实体被 2+ 个 MOD 替换）
3. **单件不误报**（只有 1 个 MOD 替换某个实体时不算冲突）
4. 数量对得上：statusCounts.duplicate == 参与冲突的 MOD 数
5. 筛选 statusFilter=7 只留参与冲突的
6. 禁用/删除后冲突关系跟着变（缓存不能残留）
7. 明细里能看出「谁和谁抢」（tag / count / mods 字段齐全）
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

from guard import protect_user_data  # noqa: E402

protect_user_data(verbose=False)

import app.modmanager as MM  # noqa: E402

FAILS: list[str] = []


def check(name, ok, extra=""):
    print(("  ok   " if ok else "  FAIL ") + name + (("  " + str(extra)) if extra else ""))
    if not ok:
        FAILS.append(name)


def mk(name, cat, tags, enabled=True, workshop=None):
    """造一条够用的 MOD 记录。"""
    return {
        "name": name, "path": f"C:/fake/{name}.vpk",
        "title": name, "stem": name,
        "category": cat, "categoryAuto": cat,
        "catTags": list(tags), "enabled": enabled,
        "inWorkshopDir": bool(workshop), "workshopId": workshop or "",
        "favorited": False, "hasUpdate": False, "size": 1000,
        "importText": "2026-12-01",
    }


def main() -> int:
    mgr = MM.ModManager()

    # ---------------------------------------------------- 1. 基本判定
    print("=== 1. 同一实体被 2 个 MOD 替换 = 冲突 ===")
    mgr._all_local = [
        mk("武士刀A", "weapon", ["武士刀"]),
        mk("武士刀B", "weapon", ["武士刀"]),
        mk("M16唯一", "weapon", ["M16 突击步枪"]),      # 只有 1 个 → 不算
        mk("CoachA", "survivor", ["Coach"]),
        mk("CoachB", "survivor", ["Coach"]),
    ]
    mgr._all_workshop = []
    mgr._apply_filter()

    groups = mgr.duplicateGroups
    tags = [g["tag"] for g in groups]
    check("找出「武士刀」", "武士刀" in tags, tags)
    check("找出「Coach」", "Coach" in tags, tags)
    check("★ 单件的 M16 不算冲突", "M16 突击步枪" not in tags, tags)
    check("冲突组数是 2", len(groups) == 2, len(groups))

    # 每组字段齐全
    g0 = groups[0]
    check("有 tag", "tag" in g0, list(g0))
    check("有 count", "count" in g0, list(g0))
    check("有 mods", "mods" in g0 and len(g0["mods"]) == g0["count"], list(g0))
    check("mods 里有 name", "name" in g0["mods"][0], g0["mods"][0])

    # ------------------------------------------- 2. 不参与的分类不报
    print("=== 2. 地图 / 脚本 / HUD / L4N 不参与重复检测 ===")
    mgr._all_local = [
        mk("地图A", "map", ["de_dust2"]),
        mk("地图B", "map", ["de_dust2"]),
        mk("脚本A", "script", ["某脚本"]),
        mk("脚本B", "script", ["某脚本"]),
        mk("HUD A", "hud", ["某HUD"]),
        mk("HUD B", "hud", ["某HUD"]),
        mk("L4N A", "l4n", ["L4N"]),
        mk("L4N B", "l4n", ["L4N"]),
        mk("音效A", "sound", ["某音效"]),
        mk("音效B", "sound", ["某音效"]),
    ]
    mgr._apply_filter()
    check("★ 这些分类一个都不算冲突", mgr.duplicateCount == 0,
          [g["tag"] for g in mgr.duplicateGroups])
    check("重复的 MOD 数是 0", mgr.statusCounts.get("duplicate") == 0,
          mgr.statusCounts.get("duplicate"))

    # ---------------------------------------------------- 3. 数量对得上
    print("=== 3. 数量：statusCounts.duplicate == 参与冲突的 MOD 数 ===")
    mgr._all_local = [
        mk("刀1", "weapon", ["武士刀"]),
        mk("刀2", "weapon", ["武士刀"]),
        mk("刀3", "weapon", ["武士刀"]),
        mk("枪1", "weapon", ["M16 突击步枪"]),
        mk("枪2", "weapon", ["M16 突击步枪"]),
        mk("独立", "weapon", ["AK-47 突击步枪"]),        # 不冲突
        mk("地图", "map", ["某地图"]),
    ]
    mgr._apply_filter()
    dup_mods = mgr.statusCounts.get("duplicate")
    check("参与冲突的 MOD 是 5 个（3 刀 + 2 枪）", dup_mods == 5, dup_mods)

    # 一个 MOD 同时替换两个冲突实体，只能算一次
    mgr._all_local = [
        mk("双换", "weapon", ["武士刀", "M16 突击步枪"]),
        mk("刀", "weapon", ["武士刀"]),
        mk("枪", "weapon", ["M16 突击步枪"]),
    ]
    mgr._apply_filter()
    check("★ 一个 MOD 占两个冲突也只算一次",
          mgr.statusCounts.get("duplicate") == 3,
          mgr.statusCounts.get("duplicate"))

    # ---------------------------------------------------- 4. 筛选
    print("=== 4. setStatusFilter(7) 只留参与冲突的 ===")
    mgr.setStatusFilter(7)
    shown = [m.get("name") for m in mgr._all.items()] if hasattr(mgr._all, "items") else []
    n_shown = mgr.allModel.rowCount()
    check("筛选后列表条数 == 冲突 MOD 数", n_shown == 3, f"{n_shown} vs 3")

    mgr.setStatusFilter(0)
    check("切回全部后条数恢复", mgr.allModel.rowCount() == 3,
          mgr.allModel.rowCount())

    # ---------------------------------------------------- 5. 缓存不能残留
    print("=== 5. 改数据后冲突关系要跟着变（缓存不能残留）===")
    mgr._all_local = [
        mk("A", "weapon", ["武士刀"]),
        mk("B", "weapon", ["武士刀"]),
    ]
    mgr._apply_filter()
    check("初始有 1 组冲突", mgr.duplicateCount == 1, mgr.duplicateCount)

    # 删掉一个 → 冲突消失
    mgr._all_local = [mk("A", "weapon", ["武士刀"])]
    mgr._apply_filter()
    check("★ 删掉一个后不再冲突", mgr.duplicateCount == 0,
          f"duplicateCount={mgr.duplicateCount}（缓存没清就会还是 1）")

    # ---------------------------------------------------- 6. 真实数据
    print("=== 6. 真实 101 个 MOD（这台机器有的话）===")
    addons = r"E:\SteamLibrary\steamapps\common\Left 4 Dead 2\left4dead2\addons"
    if not os.path.isdir(addons):
        print("  [skip] 没有 L4D2 addons 目录")
    else:
        real = MM.ModManager()
        real.setAddonsDir(addons, quiet=True)
        real._scan_worker()
        total = len(real._all_local or [])
        groups = real.duplicateGroups
        print(f"  {total} 个 MOD → {len(groups)} 组冲突，"
              f"{real.statusCounts.get('duplicate')} 个 MOD 参与")
        check("真实数据里能找到冲突", len(groups) > 0, len(groups))

        # 每组都至少 2 个 MOD
        check("每组都 ≥2 个 MOD", all(g["count"] >= 2 for g in groups),
              [g["count"] for g in groups if g["count"] < 2])

        # 冲突的实体名必须都是三大类的
        bad = []
        for g in groups:
            for m in g["mods"]:
                # 用 path 回查分类
                hit = next((x for x in (real._all_local or [])
                            if x.get("path") == m["path"]), None)
                if hit and str(hit.get("category") or "") not in real.DUP_CATEGORIES:
                    bad.append((g["tag"], hit.get("category")))
        check("★ 冲突只来自 人物/武器/物品", not bad, bad[:4])

        # 筛选条数对得上
        real.setStatusFilter(7)
        check("筛选后的条数 == 参与冲突的 MOD 数",
              real.allModel.rowCount() == real.statusCounts.get("duplicate"),
              f"{real.allModel.rowCount()} vs {real.statusCounts.get('duplicate')}")
        real.setStatusFilter(0)

    # ------------------------------------------ 7. 点冲突行 → 选中相关 MOD
    print("=== 7. selectDuplicateGroup：点一行就勾上那一组 ===")
    mgr2 = MM.ModManager()
    mgr2._all_local = [
        mk("刀1", "weapon", ["武士刀"], enabled=True),
        mk("刀2", "weapon", ["武士刀"], enabled=False),
        mk("刀3", "weapon", ["武士刀"], enabled=True),
        mk("枪1", "weapon", ["M16 突击步枪"]),
        mk("枪2", "weapon", ["M16 突击步枪"]),
        mk("独立", "weapon", ["AK-47 突击步枪"]),
    ]
    mgr2._all_workshop = []
    mgr2._apply_filter()

    r = mgr2.selectDuplicateGroup("武士刀")
    check("返回 ok", r.get("ok") is True, r)
    check("★ 选中了 3 个（武士刀那组）", r.get("count") == 3, r.get("count"))
    check("checkedCount 对得上", mgr2.checkedCount == 3, mgr2.checkedCount)

    # 只勾了武士刀那组，枪那组不该被选中
    checked_names = sorted(m.get("name") for m in mgr2._all_local if m.get("checked"))
    check("★ 只选中武士刀那组", checked_names == ["刀1", "刀2", "刀3"], checked_names)

    # 再点另一组：要**替换**而不是累加
    r2 = mgr2.selectDuplicateGroup("M16 突击步枪")
    check("点第二组返回 2", r2.get("count") == 2, r2.get("count"))
    check("★ 选中数变成 2（不是累加成 5）", mgr2.checkedCount == 2,
          mgr2.checkedCount)
    checked_names = sorted(m.get("name") for m in mgr2._all_local if m.get("checked"))
    check("换成了枪那组", checked_names == ["枪1", "枪2"], checked_names)

    # 不存在 / 无冲突的实体
    r3 = mgr2.selectDuplicateGroup("不存在的实体")
    check("找不到的实体返回 ok=False", r3.get("ok") is False, r3)
    r4 = mgr2.selectDuplicateGroup("AK-47 突击步枪")
    check("只有 1 个 MOD 的实体不算冲突", r4.get("ok") is False, r4)

    # ------------------------------------------ 8. 卡片上的冲突标注
    print("=== 8. 卡片标注：dupText / dupCount ===")
    mgr2._apply_filter()
    by_name = {m.get("name"): m for m in mgr2._all_local}
    check("刀1 有 dupText", by_name["刀1"].get("dupText") == "武士刀 ×3",
          by_name["刀1"].get("dupText"))
    check("刀1 的 dupCount 是 3", by_name["刀1"].get("dupCount") == 3,
          by_name["刀1"].get("dupCount"))
    check("刀1 的 dupTags 含武士刀",
          "武士刀" in (by_name["刀1"].get("dupTags") or []),
          by_name["刀1"].get("dupTags"))
    check("★ 独立那条没有标注", by_name["独立"].get("dupText") == "",
          repr(by_name["独立"].get("dupText")))

    # 同时参与两个冲突的 MOD
    mgr2._all_local = [
        mk("双换", "weapon", ["武士刀", "M16 突击步枪"]),
        mk("刀", "weapon", ["武士刀"]),
        mk("枪", "weapon", ["M16 突击步枪"]),
    ]
    mgr2._apply_filter()
    sh = next(m for m in mgr2._all_local if m.get("name") == "双换")
    text = str(sh.get("dupText") or "")
    check("★ 双换的 MOD 标出两个冲突",
          "武士刀" in text and "M16" in text, text)

    # ------------------------------------------ 10. 侧栏「已重复」的子项
    print("=== 10. dupSideItems / setDupFilter ===")
    mgr3 = MM.ModManager()
    mgr3._all_local = [
        mk("刀1", "weapon", ["武士刀"]),
        mk("刀2", "weapon", ["武士刀"]),
        mk("刀3", "weapon", ["武士刀"]),
        mk("T1", "survivor", ["Tank"]),
        mk("T2", "survivor", ["Tank"]),
        mk("独立", "weapon", ["AK-47 突击步枪"]),
    ]
    mgr3._all_workshop = []
    mgr3._apply_filter()

    items = mgr3.dupSideItems
    check("子项有 2 个（武士刀 + Tank）", len(items) == 2, len(items))
    labels = [it["label"] for it in items]
    check("★ 名字是「重复」+ 实体名", "重复武士刀" in labels and "重复Tank" in labels,
          labels)
    check("★ 冲突多的排前面", items[0]["tag"] == "武士刀" and items[0]["count"] == 3,
          f"{items[0]['tag']}={items[0]['count']}")
    check("Tank 的 count 是 2",
          next(it["count"] for it in items if it["tag"] == "Tank") == 2)

    # 左键筛
    #
    # ★ 语义变了（用户第二次扩展）：`setDupFilter` 现在被两个入口共用 ——
    #   「已重复」下的项 和 「所有武器」下的项。所以它**不再无条件**
    #   切到 statusFilter=7，只有从「已重复」进来时才保证。
    #   这里先手动进「已重复」，模拟真实路径。
    mgr3.setStatusFilter(7)
    mgr3.setDupFilter("Tank")
    check("切到 Tank 后 dupTag 是 Tank", mgr3.dupTag == "Tank", mgr3.dupTag)
    check("从「已重复」进来时仍是 statusFilter=7",
          mgr3.statusFilter == 7, mgr3.statusFilter)
    check("★ 列表只剩 2 个（抢 Tank 的）", mgr3.allModel.rowCount() == 2,
          mgr3.allModel.rowCount())

    # 再点一次取消
    mgr3.setDupFilter("Tank")
    check("再点一次取消该项", mgr3.dupTag == "", mgr3.dupTag)
    check("回到「已重复」总览（5 个冲突 MOD）",
          mgr3.allModel.rowCount() == 5, mgr3.allModel.rowCount())

    # 切状态要清掉
    mgr3.setDupFilter("Tank")
    mgr3.setStatusFilter(0)
    check("★ 切到全部模组时清掉单项筛选", mgr3.dupTag == "", mgr3.dupTag)
    check("列表恢复成全部 6 个", mgr3.allModel.rowCount() == 6,
          mgr3.allModel.rowCount())

    # 右键选中
    mgr3.setStatusFilter(7)
    r5 = mgr3.selectDuplicateGroup("Tank")
    check("右键选中 Tank 那组", r5.get("ok") is True and r5.get("count") == 2, r5)

    # ★★ 点过子项之后，必须能回到「全部重复」
    #
    # 用户报的：「已重复点了个二级内容导致无法看全部重复内容」。
    # 根因：`setStatusFilter` 开头「值没变就 return」，而点「重复Tank」后
    # statusFilter 已经是 7，再点「已重复」值仍是 7 → 直接 return，
    # 清 `_cat_tag` 那段根本没跑，永远看不到全部。
    mgr3.setStatusFilter(7)
    mgr3.setDupFilter("Tank")
    check("点 Tank 后被筛住", mgr3.dupTag == "Tank", mgr3.dupTag)
    n_tank = mgr3.allModel.rowCount()

    mgr3.setStatusFilter(7)          # 再点「已重复」整行
    check("★ 再点「已重复」能回到全部（dupTag 清空）",
          mgr3.dupTag == "", mgr3.dupTag)
    check("★ 列表从 Tank 的 2 条恢复成全部冲突项",
          mgr3.allModel.rowCount() > n_tank,
          f"{n_tank} → {mgr3.allModel.rowCount()}")

    # 「全部重复」这一条：tag 为空、置顶、带总数
    full = mgr3.dupSideItemsFull
    check("★ 完整列表含「全部重复」", len(full) > 0
          and full[0].get("tag") == "", full[0] if full else None)
    check("「全部重复」置顶", full[0].get("label") == "全部重复",
          full[0].get("label") if full else None)
    check("「全部重复」的 count = 参与冲突的 MOD 数",
          full[0].get("count") == mgr3.statusCounts.get("duplicate"),
          f"{full[0].get('count')} vs {mgr3.statusCounts.get('duplicate')}")
    check("其余项仍是「重复X」",
          all(str(it.get("label", "")).startswith("重复") for it in full[1:]),
          [it.get("label") for it in full[1:3]])

    # ------------------------------------------ 11. 大类下展开具体项
    print("=== 11. catSideItems：大类下的具体项（按分组）===")
    mgr4 = MM.ModManager()
    mgr4._all_local = [
        mk("枪A", "weapon", ["M16 突击步枪"]),
        mk("枪B", "weapon", ["M16 突击步枪"]),
        mk("枪C", "weapon", ["AK-47 突击步枪"]),
        mk("刀A", "weapon", ["武士刀"]),
        mk("掷A", "weapon", ["燃烧瓶"]),
        mk("人A", "survivor", ["Coach"]),
        mk("人B", "survivor", ["Hunter"]),
        mk("图A", "map", ["某地图"]),
    ]
    mgr4._all_workshop = []
    mgr4._apply_filter()

    mgr4.setCategory("weapon")
    groups = mgr4.catSideItems
    gnames = [g["group"] for g in groups]
    check("武器下有分组", len(groups) > 0, gnames)
    check("★ 分到「步枪」组", "步枪" in gnames, gnames)
    check("分到「近战」组", "近战" in gnames, gnames)
    check("分到「投掷」组", "投掷" in gnames, gnames)

    all_tags = [i["tag"] for g in groups for i in g["items"]]
    check("★ 含 M16 突击步枪", "M16 突击步枪" in all_tags, all_tags)
    check("★ 含 燃烧瓶（用户点名的例子）", "燃烧瓶" in all_tags, all_tags)
    check("含 武士刀", "武士刀" in all_tags, all_tags)

    # 组内按数量降序
    for g in groups:
        cnts = [i["count"] for i in g["items"]]
        check(f"{g['group']} 组内按数量降序", cnts == sorted(cnts, reverse=True), cnts)

    # 人物
    mgr4.setCategory("survivor")
    pgroups = mgr4.catSideItems
    pnames = [g["group"] for g in pgroups]
    check("人物下有「幸存者」组", "幸存者" in pnames, pnames)
    check("人物下有「特殊感染者」组", "特殊感染者" in pnames, pnames)

    # 地图这类不该有具体项
    mgr4.setCategory("map")
    check("★ 地图没有具体项（本来就不用区分）", mgr4.catSideItems == [],
          mgr4.catSideItems)

    # 大类下点具体项：不能把用户踢出自己的分类
    mgr4.setCategory("weapon")
    mgr4.setStatusFilter(0)
    mgr4.setDupFilter("M16 突击步枪")
    check("★ 点具体项后仍在「所有武器」", mgr4.categoryFilter == "weapon",
          mgr4.categoryFilter)
    check("★ 没被强制切到「已重复」", mgr4.statusFilter == 0, mgr4.statusFilter)
    check("筛出 2 个换 M16 的", mgr4.allModel.rowCount() == 2,
          mgr4.allModel.rowCount())

    # ★★ 换大类必须清掉具体项筛选，否则「一个 MOD 都不显示」
    #
    # 用户报的：「选择了分类二级里面的内容，导致点其他分类一个 MOD 不显示，
    # 应该是还在显示二级内容」。
    # 根因：`_cat_tag` 留着，筛选条件变成
    #   category == survivor AND "M16 突击步枪" in catTags → 交集为空。
    mgr4.setCategory("survivor")
    check("★ 换大类后 dupTag 清空", mgr4.dupTag == "", mgr4.dupTag)
    check("★ 换大类后列表不是空的（2 个人物）",
          mgr4.allModel.rowCount() == 2, mgr4.allModel.rowCount())

    mgr4.setCategory("map")
    check("★ 切到地图也不空", mgr4.allModel.rowCount() == 1,
          mgr4.allModel.rowCount())
    check("地图没有具体项", mgr4.catSideItems == [], mgr4.catSideItems)

    # ---------------------------------------------------- 12. 源码断言
    print("=== 12. 界面接线 ===")
    qml = open(os.path.join(ROOT, "qml", "components", "ModPanel.qml"),
               encoding="utf-8").read()
    # 用户第二次改版：「重复替换」改叫「已重复」，
    # 且具体项（重复Tank / 重复武士刀）直接列在侧栏里，不再用卡片区上方的面板。
    check("侧栏叫「已重复」", 'label: "已重复"' in qml)
    check("旧的「重复替换」已改名", 'label: "重复替换"' not in qml)
    check("★ 侧栏直接列出子项", "qDupSideItems" in qml)
    check("子项显示个数", "modelData.count" in qml)
    check("左键快速筛选", "setDupFilter" in qml)
    check("右键选中模组", "selectDuplicateGroup" in qml)
    check("★ 旧的明细面板已移除", 'objectName: "modDupPanel"' not in qml)
    # ★★ 用户要求：「添加已重复的折叠功能」
    check("★ 「已重复」可折叠", "dupExpanded" in qml)
    check("★ 折叠默认收起", "property bool dupExpanded: false" in qml)
    check("★ 「已重复」有折叠箭头", 'objectName: "modDupExpandBtn"' in qml)
    check("★ 箭头只在选中「已重复」时显示",
          "modelData.key === 7 && parent.on" in qml)
    check("★ 有「全部重复」入口", "dupSideItemsFull" in qml)
    check("卡片角标还在（标注是什么东西）", 'objectName: "modDupBadge_' in qml)
    check("子项最多 8 项、超出滚动", "dupSideFlick" in qml)
    # 用户第三次扩展：右侧折叠箭头，默认收起
    check("★ 有折叠箭头", 'objectName: "modCatExpand_"' in qml)
    # 折叠状态放在根上（page.expandedCat），默认空串 = 全部收起
    check("★ 默认收起（不是选中就展开）", 'property string expandedCat: ""' in qml)
    check("折叠状态在根上（切分类不丢）",
          "page.expandedCat === String(modelData.key)" in qml)
    check("点箭头才展开", "page.expandedCat ===" in qml)
    check("分类行点击只筛选", "setCategory(" in qml)

    # 用户第二次扩展：大类下也能展开具体项
    check("★ 大类下展开具体项", "qCatSideItems" in qml)
    check("★ 角标只在「已重复」里显示",
          "page.qStatusFilter === 7" in qml)
    check("具体项显示个数", "modelData.count" in qml)

    print()
    if FAILS:
        print(f"失败 {len(FAILS)} 项：{FAILS}")
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())

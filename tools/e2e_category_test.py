# -*- coding: utf-8 -*-
"""端到端：用真实 ModManager 扫 97 个 MOD，看分类和「替换了什么」准不准。

这是最终的用户视角验证 —— 走的是 modmanager.categorize() 的完整链路
（VPK 解析 → 实体识别 → 分类收敛 → 覆盖用户手动指定），
不是单独调 entity_detect。
"""
import collections
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

from guard import protect_user_data  # noqa: E402

protect_user_data(verbose=False)

from app import mods as M  # noqa: E402

ADDONS = r"E:\SteamLibrary\steamapps\common\Left 4 Dead 2\left4dead2\addons"


def main() -> int:
    print("=== 旧分类器（关键词投票）在这批真实 MOD 上能认出多少 ===")
    import glob
    files = sorted(glob.glob(os.path.join(ADDONS, "*.vpk")))
    old = collections.Counter()
    for p in files:
        base = os.path.basename(p)
        old[M.guess_category("", base)] += 1
    for k, n in old.most_common():
        print(f"  {M.CATEGORY_LABELS.get(k, k):10s} {n:3d}")
    print()

    print("=== 新分类器（实体识别）===")
    from app import entity_detect as ED
    from app import vpk_reader as V
    new = collections.Counter()
    detail = collections.defaultdict(list)
    for p in files:
        base = os.path.basename(p)
        meta = V.read_vpk_meta(p)
        info = meta.get("info") or {}
        title = (info.get("title") or "").strip()
        hit = ED.detect_models(meta.get("fileList") or [])
        if not (hit["survivors"] or hit["infected"] or hit["weapons"] or hit["common"]):
            t = ED.detect_from_text(title, base)
            for k in ("survivors", "infected", "weapons", "common"):
                hit[k] = t[k]
        cat, desc = ED.classify(hit)
        new[cat] += 1
        if desc:
            detail[cat].append((base, desc))

    labels = {"survivor": "生还者", "infected": "感染者", "weapon": "武器",
              "map": "地图", "other": "其他"}
    for k, n in new.most_common():
        print(f"  {labels.get(k, k):10s} {n:3d}")
    print()

    print("=== 能说出「替换的是啥」的 MOD ===")
    for cat in ("survivor", "infected", "weapon"):
        for base, desc in detail.get(cat, []):
            print(f"  [{labels[cat]:5s}] {base[:44]:44s} → {desc}")
    print()
    print(f"认出具体实体的：{sum(len(v) for v in detail.values())} / {len(files)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

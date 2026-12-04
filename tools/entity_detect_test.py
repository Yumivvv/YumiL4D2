# -*- coding: utf-8 -*-
"""实体识别回归：VPK 能不能准确说出「这个 MOD 换的是什么模型」。

## 背景

用户给了一份完整的 L4D2 实体清单（可操控幸存者 / 武器 / 近战 / 特殊重型 /
医疗道具 / 投掷物 / 弹药 / 场景互动道具），要求「分类能准确分出这些东西」。

实测改造前的水平（97 个真实 MOD）：
    其他 77 / 武器 14 / 生还者 2 / 感染者 2
也就是说 **80% 的 MOD 说不清是什么**。

改造后：能认出具体实体的 71/97，且能区分「哪个幸存者 / 哪个特感 / 哪把枪」。

## 顺带修掉的两个 VPK 解析 bug

1. **没有跳过 PreloadBytes**。条目结构是
   `crc(4) preloadBytes(2) archiveIndex(2) offset(4) length(4) term(2)`
   后面紧跟 `preloadBytes` 字节的预载数据。以前没跳，只要 preload>0
   后面就全错位 → 报「目录树里的字符串异常过长」。
   游戏本体的 `pak01_dir.vpk`（22273 条）因此**一条都读不出来**；
   97 个 MOD 的 vpk 恰好 preload 都是 0，所以一直没暴露。
2. **终结符常量写成 0x7FFF**，实际是 0xFFFF（0x7FFF 是 archiveIndex 的
   「数据在本体」哨兵值，两者混用了）。

## 本测试盯什么

不依赖这台机器的游戏安装（CI/别人电脑也能跑）：
用**纯文本**和**合成路径**验证识别逻辑；真有游戏时再补一轮真实 VPK。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from guard import protect_user_data  # noqa: E402

protect_user_data(verbose=False)

from app import entity_detect as ED  # noqa: E402

FAILS: list[str] = []


def check(name, ok, extra=""):
    print(("  ok   " if ok else "  FAIL ") + name + (("  " + str(extra)) if extra else ""))
    if not ok:
        FAILS.append(name)


def run(title, files, want_cat, want_contains=None):
    hit = ED.detect_models(files)
    if not (hit["survivors"] or hit["infected"] or hit["weapons"] or hit["common"]):
        t = ED.detect_from_text(title, "")
        for k in ("survivors", "infected", "weapons", "common"):
            hit[k] = t[k]
    cat, desc = ED.classify(hit)
    ok = cat == want_cat
    if ok and want_contains:
        ok = want_contains in desc
    check(f"{title[:34]:36s} → {want_cat}/{want_contains or ''}", ok, f"得到 {cat}/{desc}")


def main() -> int:
    # ---------------------------------------------------------------- 1. 人物
    print("=== 1. 可操控幸存者（模型路径）===")
    for model, who in (
        ("models/survivors/survivor_coach/survivor_coach.mdl", "Coach"),
        ("models/survivors/survivor_mechanic/survivor_mechanic.mdl", "Ellis"),
        ("models/survivors/survivor_gambler/survivor_gambler.mdl", "Nick"),
        ("models/survivors/survivor_producer/survivor_producer.mdl", "Rochelle"),
    ):
        run(who, [model], "survivor", who)

    print("=== 2. 初代客串幸存者（语音/材质路径）===")
    for path, who in (
        ("sound/survivors/bill/voice/bill_pain01.wav", "Bill"),
        ("sound/survivors/francis/voice/francis_attack01.wav", "Francis"),
        ("sound/survivors/louis/voice/louis_laughter01.wav", "Louis"),
        ("sound/survivors/zoey/voice/zoey_pain01.wav", "Zoey"),
    ):
        run(who, [path], "survivor", who)

    # ---------------------------------------------------------- 3. 特殊感染者
    print("=== 3. 特殊感染者（模型路径）===")
    for path, who in (
        ("models/infected/smoker.mdl", "Smoker"),
        ("models/infected/boomer.mdl", "Boomer"),
        ("models/infected/hunter.mdl", "Hunter"),
        ("models/infected/spitter.mdl", "Spitter"),
        ("models/infected/jockey.mdl", "Jockey"),
        ("models/infected/charger.mdl", "Charger"),
        ("models/infected/hulk.mdl", "Tank"),
        ("models/infected/witch.mdl", "Witch"),
    ):
        run(who, [path], "infected", who)

    print("=== 4. 普通感染者 ===")
    run("普通感染者", ["models/infected/common_male_riot.mdl"], "infected", "普通感染者")

    # ---------------------------------------------------------------- 5. 武器
    print("=== 5. 枪械（按类型分辨）===")
    for path, name in (
        ("models/w_models/weapons/w_rifle_m16a2.mdl", "M16"),
        ("models/w_models/weapons/w_rifle_ak47.mdl", "AK-47"),
        ("models/w_models/weapons/w_smg_uzi.mdl", "UZI"),
        ("models/w_models/weapons/w_pumpshotgun.mdl", "泵动霰弹"),
        ("models/w_models/weapons/w_sniper_awp.mdl", "AWP"),
        ("models/w_models/weapons/w_sniper_scout.mdl", "Scout"),
        ("models/v_models/v_grenade_launcher.mdl", "榴弹发射器"),
        ("models/w_models/weapons/w_rifle_m60.mdl", "M60"),
    ):
        run(name, [path], "weapon", name)

    print("=== 6. 近战武器 ===")
    for path, name in (
        ("models/w_models/weapons/w_fireaxe.mdl", "消防斧"),
        ("models/w_models/weapons/w_katana.mdl", "武士刀"),
        ("models/w_models/weapons/w_electric_guitar.mdl", "电吉他"),
        ("models/w_models/weapons/w_frying_pan.mdl", "平底锅"),
        ("models/w_models/weapons/w_tonfa.mdl", "警棍"),
        ("models/w_models/weapons/w_pitchfork.mdl", "干草叉"),
        ("models/w_models/weapons/w_shovel.mdl", "铁锹"),
    ):
        run(name, [path], "weapon", name)

    # ---------------------------------------------------------------- 7. 道具
    #
    # ★ 这一节现在期望 `item`，不是 `weapon`：
    #   用户要求分类改成「所有人物 / 所有武器 / 所有物品」三类，
    #   所以医疗、弹药、场景道具从「武器」里拆出来，独立成「物品」。
    #   （以前没有物品类，统统塞在 weapon 下。）
    print("=== 7. 医疗 / 弹药 → 物品（不是武器）===")
    for path, name in (
        ("models/v_models/v_medkit.mdl", "医疗包"),
        ("models/v_models/v_painpills.mdl", "止痛药"),
        ("models/v_models/v_adrenaline.mdl", "肾上腺素"),
        ("models/v_models/v_defibrillator.mdl", "除颤器"),
        ("models/v_models/v_incendiary_ammopack.mdl", "燃烧弹药包"),
        ("models/w_models/weapons/w_laser_sights.mdl", "激光瞄准器"),
    ):
        run(name, [path], "item", name)

    print("=== 7b. 投掷物 → 武器（它们是消耗型攻击手段，不是补给品）===")
    for path, name in (
        ("models/v_models/v_molotov.mdl", "燃烧瓶"),
        ("models/v_models/v_bile_flask.mdl", "胆汁炸弹"),
        ("models/v_models/v_pipebomb.mdl", "土制炸弹"),
    ):
        run(name, [path], "weapon", name)

    print("=== 8. 场景互动道具 → 物品 ===")
    for path, name in (
        ("models/props_equipment/oxygentank01.mdl", "氧气瓶"),
        ("models/props_equipment/gas_pump.mdl", "汽油桶"),
    ):
        run(name, [path], "item", name)

    # ------------------------------------------------------ 9. 关键陷阱：手臂
    print("=== 9. 陷阱：人物 mod 带的 v_arms_* 不能判成武器 ===")
    arms = [
        "models/weapons/v_arms_coach_new.mdl",
        "models/weapons/v_arms_zoey.mdl",
    ]
    run("人物手臂模型", arms, "survivor", "Coach")

    # ------------------------------------------------------ 10. 文本兜底
    print("=== 10. 没有模型路径时，靠标题也能认 ===")
    for title, want, name in (
        ("特效 b6.1-Spitter-本体 魅心迷雾2 v1", "infected", "Spitter"),
        ("【紫罗兰永恒花园】薇尔莉特主题 替换sg552", "weapon", "SG552"),
        ("雷霆之怒替换m60", "weapon", "M60"),
        ("暗月毒牙 撬棍", "weapon", "撬棍"),
    ):
        run(title, [], want, name)

    # ------------------------------------------------------ 11. 认不出要老实说
    print("=== 11. 认不出来就说 other（不许瞎猜）===")
    run("完全不认识的脚本 mod", ["scripts/vscripts/foo.nut"], "other")
    run("粒子特效", ["particles/foo.pcf"], "other")

    # ------------------------------------------------------ 12. 源码断言
    print("=== 12. VPK 解析的两个 bug 不许回来 ===")
    src = open(os.path.join(ROOT, "app", "vpk_reader.py"), encoding="utf-8").read()
    check("会跳过 PreloadBytes", "f.read(preload)" in src)
    check("终结符是 0xFFFF", "ENTRY_TERM = 0xFFFF" in src)
    check("archiveIndex 哨兵也是 0xFFFF", "DIR_ENTRY_TERM = 0xFFFF" in src)

    print()
    if FAILS:
        print(f"失败 {len(FAILS)} 项：{FAILS}")
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())

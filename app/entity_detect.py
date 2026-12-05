# -*- coding: utf-8 -*-
"""L4D2 实体识别：从 VPK 内部路径 / 标题 / 文件名，认出 mod 替换的到底是什么。

## 为什么需要这个模块

以前的分类是「关键词投票」：标题里有 `ak47` 就算武器，有 `zoey` 就算生还者。
但真实 mod 的标题五花八门（「薇尔莉特主题 替换sg552」「精绝冰骸 替换 AK47」），
而且**同一个 mod 往往同时涉及人物和武器**（人物替换会带上 v_arms_ 手臂模型），
按关键词投票必然互相打架。

## 现在的做法

L4D2 的 VPK 内部路径是**引擎自己定的命名空间**，比作者写的标题可靠得多。
所以这里建了三层证据，按可靠性从高到低：

1. **模型路径**（最硬）：`models/survivors/survivor_coach.mdl`
   → 就是 Coach 这个幸存者；`models/weapons/w_rifle_m16a2.mdl` → 就是 M16。
2. **音效路径**（次硬）：`sound/player/hunter/voice/...` → Hunter 的语音。
3. **文本线索**（兜底）：标题 / 文件名里的关键词。

实体名全部取自游戏本体 `pak01_dir.vpk` 的**真实模型名**
（121 个武器模型、186 个感染者模型、26 个场景装备、11 个幸存者动画），
不是猜的。

## 一个重要的坑

`models/weapons/v_arms_coach_new.mdl` 这类**手臂模型**属于「人物替换」的
附属产物 —— 人物 mod 换手时必然带它。以前把 `models/weapons/` 一律当武器，
于是**所有人物 mod 都被判成武器**。这里单独识别 `v_arms_*`。
"""
from __future__ import annotations

import re

# ===========================================================================
# 实体目录：键=实体 key，值=(中文名, 游戏内模型名列表/匹配式)
# ===========================================================================
# 幸版者：模型名是 survivor_xxx，但语音目录和材质目录用角色英文名
SURVIVORS: dict[str, tuple[str, tuple[str, ...]]] = {
    "coach": ("Coach", ("survivor_coach", "anim_coach", "coach", "v_arms_coach")),
    "ellis": ("Ellis", ("survivor_mechanic", "anim_mechanic", "ellis", "v_arms_mechanic")),
    "nick": ("Nick", ("survivor_gambler", "anim_gambler", "nick", "v_arms_gambler")),
    "rochelle": ("Rochelle", ("survivor_producer", "anim_producer", "rochelle", "v_arms_producer")),
    "bill": ("Bill", ("survivor_biker_nm", "anim_biker", "bill", "v_arms_bill")),
    "francis": ("Francis", ("anim_biker", "francis", "v_arms_francis")),
    "louis": ("Louis", ("survivor_biker", "louis", "v_arms_louis")),
    "zoey": ("Zoey", ("anim_teenangst", "zoey", "v_arms_zoey")),
}

# 特感（特殊感染者）：模型名 = 角色名
SPECIAL_INFECTED: dict[str, tuple[str, tuple[str, ...]]] = {
    "smoker": ("Smoker", ("smoker",)),
    "boomer": ("Boomer", ("boomer", "boomette")),
    "hunter": ("Hunter", ("hunter",)),
    "spitter": ("Spitter", ("spitter",)),
    "jockey": ("Jockey", ("jockey",)),
    "charger": ("Charger", ("charger",)),
    "tank": ("Tank", ("hulk", "tank")),
    "witch": ("Witch", ("witch",)),
}
# 普通感染者（常见变体，靠 models/infected/common_* 认）
COMMON_INFECTED = ("普通感染者", ("common_", "cim_", "infected"))

# ===========================================================================
# 武器：游戏内真实模型名 → 中文名
#
# 来源：data/_entity_catalog.json（从 pak01_dir.vpk 的 models/weapons 等目录
# 直接导出的 121 个真实模型名）。别名是为了让作者各种写法都能命中。
# ===========================================================================
# (中文名, 类别, 匹配别名)
WEAPONS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    # ---- 手枪（副武器）----
    ("9mm 手枪", "手枪", ("pistol_a", "v_pistol", "w_pistol_a", "pistola",
                        "9mm", "pistol")),
    ("马格南手枪", "手枪", ("desert_eagle", "v_desert_eagle", "w_desert_eagle",
                         "magnum", "沙鹰", "马格南")),
    ("双持手枪", "手枪", ("dual_pistola", "pistol_a_dual", "dualpistols", "双持")),
    # ---- 冲锋枪 ----
    ("UZI 冲锋枪", "冲锋枪", ("smg_uzi", "w_smg_uzi", "uzi")),
    ("消音冲锋枪", "冲锋枪", ("silenced_smg", "v_silenced_smg", "smg_silenced",
                          "mac10", "mac-10", "消音")),
    ("MP5 冲锋枪", "冲锋枪", ("smg_mp5", "v_smg_mp5", "w_smg_mp5", "mp5")),
    # ---- 霰弹枪 ----
    ("泵动霰弹枪", "霰弹枪", ("pumpshotgun", "v_pumpshotgun", "w_pumpshotgun",
                          "泵动", "单喷")),
    ("镀铬霰弹枪", "霰弹枪", ("shotgun_chrome", "v_shotgun_chrome", "chrome",
                          "镀铬")),
    ("战术霰弹枪", "霰弹枪", ("autoshotgun", "v_autoshotgun", "w_autoshot",
                           "m4super", "连喷", "自动霰弹")),
    ("SPAS-12 霰弹枪", "霰弹枪", ("shotgun_spas", "v_shotgun_spas", "spas")),
    # ---- 突击步枪 ----
    ("M16 突击步枪", "步枪", ("rifle_m16a2", "w_rifle_m16a2", "v_rifle",
                           "m16", "m16a2")),
    ("AK-47 突击步枪", "步枪", ("rifle_ak47", "v_rifle_ak47", "w_rifle_ak47",
                             "ak47", "ak-47")),
    ("SCAR 战斗步枪", "步枪", ("desert_rifle", "v_desert_rifle",
                            "w_desert_rifle", "scar", "沙漠步枪")),
    ("SG552 突击步枪", "步枪", ("rif_sg552", "v_rif_sg552", "w_rifle_sg552",
                             "sg552")),
    # ---- 狙击枪 ----
    ("狩猎步枪", "狙击枪", ("huntingrifle", "v_huntingrifle", "hunting_rifle",
                         "猎枪", "鸟狙")),
    ("军用狙击枪", "狙击枪", ("sniper_military", "v_sniper_military",
                          "w_sniper_military", "军狙")),
    ("AWP 狙击枪", "狙击枪", ("snip_awp", "sniper_awp", "w_sniper_awp", "awp")),
    ("Scout 狙击枪", "狙击枪", ("snip_scout", "sniper_scout", "w_sniper_scout",
                             "scout")),
    ("MINI-14 狙击枪", "狙击枪", ("sniper_mini14", "w_sniper_mini14", "mini14")),
    # ---- 重型 ----
    ("M60 机枪", "重型", ("rifle_m60", "v_rifle_m60", "w_rifle_m60", "m60")),
    ("榴弹发射器", "重型", ("grenade_launcher", "v_grenade_launcher",
                        "w_grenade_launcher", "榴弹")),
    ("电锯", "重型", ("chainsaw", "v_chainsaw", "w_chainsaw")),
    ("米尼冈机枪", "重型", ("minigun", "w_minigun")),
    # ---- 近战 ----
    ("消防斧", "近战", ("fireaxe", "v_fireaxe", "w_fireaxe", "消防斧")),
    ("武士刀", "近战", ("katana", "v_katana", "w_katana", "武士刀")),
    ("电吉他", "近战", ("electric_guitar", "v_electric_guitar",
                     "w_electric_guitar", "吉他")),
    ("高尔夫球杆", "近战", ("golfclub", "w_golfclub", "高尔夫")),
    ("板球棒", "近战", ("cricket_bat", "v_cricket_bat", "w_cricket_bat",
                     "板球")),
    ("棒球棍", "近战", ("bat", "v_bat", "w_bat", "棒球")),
    ("撬棍", "近战", ("crowbar", "w_crowbar", "撬棍")),
    ("大砍刀", "近战", ("machete", "v_machete", "w_machete", "砍刀")),
    ("平底锅", "近战", ("frying_pan", "v_frying_pan", "w_frying_pan", "平底锅")),
    ("警棍", "近战", ("tonfa", "v_tonfa", "w_tonfa", "警棍")),
    ("战斗小刀", "近战", ("knife_t", "v_knife_t", "w_knife_t", "小刀")),
    ("干草叉", "近战", ("pitchfork", "v_pitchfork", "w_pitchfork", "干草叉")),
    ("铁锹", "近战", ("shovel", "w_shovel", "v_shovel", "铁锹", "铲子")),
    ("锤子", "近战", ("hammer", "w_hammer", "锤")),
    ("扳手", "近战", ("wrench", "w_wrench", "扳手")),
    # ---- 投掷物 ----
    ("燃烧瓶", "投掷", ("molotov", "v_molotov", "w_eq_molotov", "燃烧瓶")),
    ("土制炸弹", "投掷", ("pipebomb", "pipe_bomb", "v_pipebomb",
                       "w_eq_pipebomb", "土制炸弹")),
    ("胆汁炸弹", "投掷", ("bile_flask", "v_bile_flask", "w_eq_bile_flask",
                       "胆汁", "呕吐")),
    # ---- 医疗 / 道具 ----
    ("医疗包", "医疗", ("medkit", "v_medkit", "w_eq_medkit", "first_aid",
                     "医疗包", "急救包")),
    ("止痛药", "医疗", ("painpills", "pain_pills", "v_painpills",
                     "w_eq_painpills", "止痛")),
    ("肾上腺素", "医疗", ("adrenaline", "v_adrenaline", "w_eq_adrenaline",
                      "肾上腺素")),
    ("除颤器", "医疗", ("defibrillator", "v_defibrillator",
                     "w_eq_defibrillator", "除颤", "电击器")),
    # ---- 弹药 ----
    ("燃烧弹药包", "弹药", ("incendiary_ammopack", "v_incendiary_ammopack",
                        "w_eq_incendiary", "燃烧弹药")),
    ("爆炸弹药包", "弹药", ("explosive_ammopack", "v_explosive_ammopack",
                        "w_eq_explosive", "爆炸弹药")),
    ("激光瞄准器", "弹药", ("laser_sights", "w_laser_sights", "激光")),
    ("弹药堆", "弹药", ("ammo_stack", "w_eq_ammo", "v_ammo")),
    # ---- 场景互动道具 ----
    ("汽油桶", "场景道具", ("gascan", "gascan", "油桶", "汽油桶")),
    ("丙烷罐", "场景道具", ("propanetank", "propane", "丙烷")),
    ("氧气瓶", "场景道具", ("oxygentank", "oxygen", "氧气")),
    ("烟花箱", "场景道具", ("fireworks", "firework", "烟花")),
    # ---- 其它模型（武器槽位 / NPC / 尸体）----
    ("可乐罐", "道具", ("w_cola", "v_cola")),
    ("救援飞行员", "NPC", ("rescue_pilot",)),
    ("尸体模型", "NPC", ("dead_pilot", "dead_")),
)

# 武器类别 → 侧边栏大类
WEAPON_KIND = {
    "手枪": "武器", "冲锋枪": "武器", "霰弹枪": "武器", "步枪": "武器",
    "狙击枪": "武器", "重型": "武器", "近战": "武器", "投掷": "武器",
    "医疗": "物品", "弹药": "物品", "场景道具": "道具", "道具": "道具",
    "NPC": "人物",
}

# ★ 二级标签的**分组名**（侧边栏那排具体名字按这个分组显示）。
#
#   用户要求：「去掉什么具体哪个，改成分组形式」——
#   也就是不要「具体是谁 / 具体哪把」这种口语标题，改成正经分组：
#
#      幸存者      Coach  Ellis  Nick  …
#      特殊感染者   Hunter Charger …
#      近战        消防斧 武士刀 …
#      步枪        AK-47  M16  …
#
#   按 (大类, 细分类) 两级查：人物要分「幸存者 / 特感 / 普通感染者」，
#   武器要分「手枪 / 冲锋枪 / 近战 / 投掷…」。
TAG_GROUPS: dict[str, list[tuple[str, tuple[str, ...]]]] = {
    "survivor": [
        ("幸存者", ("Coach", "Ellis", "Nick", "Rochelle",
                    "Bill", "Francis", "Louis", "Zoey")),
        ("特殊感染者", ("Smoker", "Boomer", "Hunter", "Spitter",
                        "Jockey", "Charger", "Tank", "Witch")),
        ("普通感染者", ("普通感染者",)),
    ],
    "weapon": [
        ("手枪", ()),
        ("冲锋枪", ()),
        ("霰弹枪", ()),
        ("步枪", ()),
        ("狙击枪", ()),
        ("近战", ()),
        ("投掷", ()),
        ("重型", ()),
        ("NPC", ()),
    ],
    "item": [
        ("医疗", ()),
        ("弹药", ()),
        ("场景道具", ()),
        ("道具", ()),
    ],
}


def tag_group(category: str, tag_name: str) -> str:
    """这个具体名字属于哪个分组（用于侧栏二级标签的分组标题）。

    人物走 `TAG_GROUPS["survivor"]` 的显式名单；武器/物品按 `WEAPONS`
    表里的 `kind` 字段查。查不到就返回该大类的兜底分组名。
    """
    cat = str(category or "")
    name = str(tag_name or "")

    if cat == "survivor":
        for group, names in TAG_GROUPS["survivor"]:
            if name in names:
                return group
        return "其它人物"

    if cat in ("weapon", "item"):
        # 先在 WEAPONS 里按显示名找到 kind
        for wname, kind, _aliases in WEAPONS:
            if wname == name:
                # kind 直接就是分组名（手枪 / 近战 / 医疗 …）
                return kind
        return "其它"

    return "其它"


# 手臂模型：人物 mod 换手时必然带，**不能**当武器证据
_ARMS_RE = re.compile(r"(?:^|/)(?:v_arms_[a-z0-9_]+|.*_arms)\.mdl$")


def _norm_paths(file_list) -> list[str]:
    return [str(p).lower().replace("\\", "/").lstrip("/") for p in (file_list or [])]


def is_arms_model(low_path: str) -> bool:
    """这个路径是不是「手臂」模型（人物附属物，不是武器本体）。"""
    return bool(_ARMS_RE.search(str(low_path or "")))


# ===========================================================================
# 识别主体
# ===========================================================================
def detect_models(file_list) -> dict:
    """从 VPK 路径识别「这个 mod 动了哪些实体模型」。

    返回：
        {
          "survivors": [{"key","label"}...],   # 幸存者
          "infected":  [...],                  # 特感
          "common":    bool,                   # 普通感染者
          "weapons":   [{"name","kind","label"}...],
          "arms":      [幸存者 key...],         # v_arms_* 指向的人物
          "modelPaths": int,                   # 含 models/ 的条目数
          "evidence":  str,                    # 命中最强的那条路径（调试用）
        }
    """
    paths = _norm_paths(file_list)
    res = {
        "survivors": [], "infected": [], "common": False,
        "weapons": [], "arms": [], "modelPaths": 0, "evidence": "",
    }
    seen_s: set[str] = set()
    seen_i: set[str] = set()
    seen_w: set[str] = set()

    for p in paths:
        if "models/" in p or "sound/player/" in p or "sound/survivors/" in p:
            res["modelPaths"] += 1

        # ---- 1. 手臂模型：归属到人物，不算武器 ----
        if is_arms_model(p):
            for key, (label, aliases) in SURVIVORS.items():
                if any(a in p for a in aliases if a.startswith(("v_arms", "survivor_", "anim_"))):
                    if key not in seen_s:
                        seen_s.add(key)
                        res["survivors"].append({"key": key, "label": label})
                        res["evidence"] = res["evidence"] or p
                    break
            continue

        # ---- 2. 幸存者模型 / 材质 / 语音 ----
        if p.startswith("models/survivors/") or "sound/survivors/" in p:
            for key, (label, aliases) in SURVIVORS.items():
                # 模型名优先；语音目录用角色英文名
                if any(a in p for a in aliases):
                    if key not in seen_s:
                        seen_s.add(key)
                        res["survivors"].append({"key": key, "label": label})
                        res["evidence"] = res["evidence"] or p
                    break

        # ---- 3. 感染者 ----
        elif p.startswith("models/infected/"):
            base = p.rsplit("/", 1)[-1]
            if base.startswith(("common_", "cim_")):
                res["common"] = True
                res["evidence"] = res["evidence"] or p
                continue
            for key, (label, aliases) in SPECIAL_INFECTED.items():
                if any(a in base for a in aliases):
                    if key not in seen_i:
                        seen_i.add(key)
                        res["infected"].append({"key": key, "label": label})
                        res["evidence"] = res["evidence"] or p
                    break
        elif p.startswith("sound/player/") or "sound/infected/" in p:
            for key, (label, aliases) in SPECIAL_INFECTED.items():
                if "/%s/" % key in p or any("/" + a + "/" in p for a in aliases):
                    if key not in seen_i:
                        seen_i.add(key)
                        res["infected"].append({"key": key, "label": label})
                        res["evidence"] = res["evidence"] or p
                    break

        # ---- 4. 武器 / 物品 ----
        #
        # ★ 范围要放宽到「任何 models/ 下的东西」：
        #   实测有 mod 把武器模型放在 `models/props_office/`（泰拉瑞亚的箱子）、
        #   `models/props_vehicles/`（赛车），只认 models/weapons/ 会漏。
        #   但 `models/props/` / `props_*` 纯场景装饰又太多噪音，
        #   所以这里只认**已知实体名命中**的，不按目录一刀切。
        if p.startswith("models/") or "sound/weapons/" in p \
                or "materials/models/weapons/" in p \
                or "materials/models/v_models/" in p:
            for name, kind, aliases in WEAPONS:
                if any(a in p for a in aliases):
                    if name not in seen_w:
                        seen_w.add(name)
                        res["weapons"].append({"name": name, "kind": kind,
                                               "label": WEAPON_KIND.get(kind, "武器")})
                        res["evidence"] = res["evidence"] or p
                    break
    return res


def detect_from_text(title: str, filename: str = "") -> dict:
    """从标题 / 文件名猜实体（没有 VPK 或 VPK 里没模型时的兜底）。

    只看「替换 XXX」里的 XXX 和整个标题里的武器/人物名。
    """
    text = f"{title or ''} {filename or ''}".lower()
    res = {"survivors": [], "infected": [], "common": False,
           "weapons": [], "arms": [], "modelPaths": 0, "evidence": ""}
    seen_s, seen_i, seen_w = set(), set(), set()

    for key, (label, aliases) in SURVIVORS.items():
        if any(a in text for a in aliases if len(a) > 3):
            if key not in seen_s:
                seen_s.add(key)
                res["survivors"].append({"key": key, "label": label})

    for key, (label, aliases) in SPECIAL_INFECTED.items():
        if key in text:
            if key not in seen_i:
                seen_i.add(key)
                res["infected"].append({"key": key, "label": label})

    for name, kind, aliases in WEAPONS:
        if any(a in text for a in aliases):
            if name not in seen_w:
                seen_w.add(name)
                res["weapons"].append({"name": name, "kind": kind,
                                       "label": WEAPON_KIND.get(kind, "武器")})
    return res


def classify(hit: dict) -> tuple[str, str]:
    """把识别结果收敛成一个**细分类** key + 一句人话说明。

    细分类是：
        survivor / infected / weapon / item / map / other

    ★ 上层（app/mods.py 的 `to_category`）再把 survivor+infected 合并成
      「所有人物」，weapon → 「所有武器」，item → 「所有物品」。
      分层的原因：感染者本质上也是「人物」，但内部还要知道它具体是哪个特感。

    优先级（越靠前越具体、越可信）：
        人物 > 特感 > 武器 > 物品 > 其他

    ★ 人物优先于武器，是因为人物 mod 必然带 `v_arms_*` / `models/weapons/v_arms_*`
      手臂模型；若按「有武器模型就是武器」判，所有人物 mod 都会跑到武器去。
    """
    if hit.get("survivors"):
        names = "、".join(x["label"] for x in hit["survivors"][:3])
        return "survivor", names
    if hit.get("infected"):
        names = "、".join(x["label"] for x in hit["infected"][:3])
        return "infected", names
    if hit.get("common"):
        return "infected", "普通感染者"
    if hit.get("weapons"):
        ws = hit["weapons"]
        kinds = {w["kind"] for w in ws}
        names = "、".join(w["name"] for w in ws[:3])
        # ★ 医疗 / 弹药 / 场景道具 归「物品」；近战 / 枪械 / 投掷 归「武器」。
        #   （以前没有独立「物品」分类，统统塞进 weapon —— 用户要求分成三类。）
        if kinds <= {"医疗", "弹药"}:
            return "item", names
        if kinds <= {"医疗", "弹药", "场景道具", "道具"}:
            return "item", names
        if kinds and kinds <= {"场景道具", "道具"}:
            return "item", names
        return "weapon", names
    return "other", ""

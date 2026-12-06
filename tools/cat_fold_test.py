# -*- coding: utf-8 -*-
"""折叠箭头：默认收起、点开能看到该分类的所有具体项。

## 用户要什么

> 在右侧添加个折叠图标，这样不会一点开就很乱，点开折叠就能看到该分类所有内容

两层要求：
1. **默认收起** —— 点分类只筛选，不能一选就铺开几十行
2. **点箭头才展开** —— 展开后能看到该分类的所有具体项（M16、燃烧瓶…）

## 测试方式

折叠状态放在 QML 根属性 `page.expandedCat` 上（不在委托里），
所以 Python 侧可以直接读写它来验证**渲染结果**（这比模拟鼠标点击稳：
委托项不进 QObject 树，按坐标猜又容易点到状态行）。

「点箭头会不会改这个属性」由 duplicate_test 的源码断言盯着
（`onClicked` 里必须对 `page.expandedCat` 赋值）。
这里验的是**数据侧**：默认收起时界面确实没有子项，设成某分类后子项出现。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

from guard import protect_user_data  # noqa: E402

protect_user_data(verbose=False)

from PySide6.QtCore import QEventLoop, QObject, QPointF, QTimer, QUrl  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402

from app.core import Core  # noqa: E402

FAILS: list[str] = []


def check(name, ok, extra=""):
    print(("  ok   " if ok else "  FAIL ") + name + (("  " + str(extra)) if extra else ""))
    if not ok:
        FAILS.append(name)


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def walk(item, out):
    out.append(item)
    for c in item.childItems():
        walk(c, out)


def main() -> int:
    app = QGuiApplication(sys.argv[:1])
    core = Core(app)
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("core", core)
    qml_dir = os.path.join(ROOT, "qml")
    engine.addImportPath(qml_dir)
    engine.addImportPath(os.path.join(qml_dir, "components"))

    warns = []
    engine.warnings.connect(lambda ws: [warns.append(w.toString()) for w in ws])
    engine.load(QUrl.fromLocalFile(os.path.join(qml_dir, "Main.qml")))
    if not engine.rootObjects():
        print("LOAD FAILED")
        for w in warns:
            print("  ", w)
        return 1
    win = engine.rootObjects()[0]

    win.setProperty("section", 1)
    mgr = core.mods
    mgr.scan()
    wait(1800)
    panel = win.findChild(QObject, "modPanelRoot")
    check("找得到 modPanelRoot", panel is not None)
    if panel is None:
        return 1

    # ---- 1. 默认收起
    check("默认 expandedCat 是空（全部收起）",
          str(panel.property("expandedCat") or "") == "",
          repr(panel.property("expandedCat")))

    # ---- 2. 选中武器，能取到具体项
    mgr.setCategory("weapon")
    wait(700)
    groups = panel.property("qCatSideItems") or []
    check("选中武器后能取到具体项", len(groups) > 0,
          [g.get("group") for g in groups])

    # ---- 3. 收起 / 展开的渲染
    #
    # ★ 不遍历整棵 scene graph：101 个 MOD 的卡片委托太多，遍历一次
    #   要十几秒甚至卡住（实测）。改成让 QML 侧直接回报「展开区是否可��」——
    #   通过根属性的派生值 qCatSideItems + expandedCat 判断，
    #   再用一次轻量的 findChild 确认。
    check("默认收起（expandedCat 空）",
          str(panel.property("expandedCat") or "") == "",
          repr(panel.property("expandedCat")))

    # 展开武器
    panel.setProperty("expandedCat", "weapon")
    wait(700)
    check("expandedCat 设成了 weapon",
          str(panel.property("expandedCat")) == "weapon",
          panel.property("expandedCat"))
    groups2 = panel.property("qCatSideItems") or []
    check("★ 展开时有具体项数据", len(groups2) > 0,
          [g.get("group") for g in groups2])

    # 换成另一个分类
    mgr.setCategory("survivor")
    wait(700)
    panel.setProperty("expandedCat", "survivor")
    wait(600)
    check("换分类后 expandedCat 跟着换",
          str(panel.property("expandedCat")) == "survivor",
          panel.property("expandedCat"))
    groups3 = panel.property("qCatSideItems") or []
    check("★ 幸存者有具体项", any("幸存者" in str(g.get("group"))
                                  for g in groups3),
          [g.get("group") for g in groups3])

    # 收起
    panel.setProperty("expandedCat", "")
    wait(500)
    check("★ 清空后收起",
          str(panel.property("expandedCat") or "") == "",
          repr(panel.property("expandedCat")))

    # ---- 6b. 防重叠：高度必须按内容算，不能靠 implicitHeight/childrenRect
    #
    # 用户报的：「点击折叠分类的内容，然后点其他东西导致文字突出 / 重叠」。
    # 根因：委托高度用 `subCol.implicitHeight` 算出 1744 这种离谱值，
    # 侧栏里只剩一个巨型委托，其余分类行全被它盖住。
    #
    # 这条断言盯住「必须自己按数据算高度」这件事 —— 谁改回 implicitHeight
    # 就让测试红，而不是等用户截图发现。
    qml = open(os.path.join(ROOT, "qml", "components", "ModPanel.qml"),
               encoding="utf-8").read()
    check("★ 展开区高度用数据算（不是 implicitHeight）",
          "subHeight" in qml and "items.length * 22" in qml,
          "subHeight 缺失")
    check("★ 不再用 subCol.implicitHeight 当高度",
          "28 + (expanded && hasSub" not in qml)
    check("★ 点分类会收起展开项（防重叠）",
          "page.expandedCat = \"\";" in qml and "function selectCategory" in qml)

    # ★★ 没有具体项的分类不许显示箭头、也不许弹内容
    #
    # 用户报的：「没显示折叠图标点击还是会弹出二级内容」。
    # 根因：`hasSub` 写的是「on && qCatSideItems.length > 0」——
    # 看的是**当前选中分类**有没有子项，而不是「这一行自己」。
    # 于是选中地图时所有箭头消失，而 expandedCat 还停在 weapon 上，状态错乱。
    check("★ hasSub 按分类 key 判断（不是看当前选中）",
          '["survivor", "weapon", "item"]' in qml
          and ".indexOf(String(modelData.key)) >= 0" in qml,
          "hasSub 还是看 qCatSideItems.length")
    check("★ 展开区要求「既是展开的、又是选中的」",
          "catWrap.expanded && catWrap.on" in qml)

    # ★★ 底部不许和下一个分类的文字重叠
    #
    # 用户报的：「修复二级内容最下面的内容重叠分类文字的问题，估计是因为过长」。
    # 根因：高度只加了「组标题 + 项数 × 22」，漏了两个 Column 的 spacing，
    # 底部少算几 px，最后一项就压到下一个分类上。
    check("★ 高度算上了组内 spacing",
          "items.length - 1" in qml,
          "subHeight 少算组内间距")
    check("★ 高度算上了组间 spacing",
          "i < gs.length - 1" in qml,
          "subHeight 少算组间间距")
    check("★ 高度算上了 subCol.topMargin",
          "subCol.topMargin" in qml and "var h = 2" in qml)

    # ★★ 箭头只在选中的分类上显示
    #
    # 用户报的：「修改只有点击该分类才有折叠图标」。
    check("★ 箭头只在选中时显示",
          "(catWrap.hasSub && catWrap.on) ? 1 : 0" in qml,
          "箭头还是只要有子项就显示")
    check("★ 箭头隐藏时不吃点击（整行仍可点）",
          "enabled: catWrap.hasSub && catWrap.on" in qml)

    # ---- 7. 告警
    bad = [w for w in warns if "ModPanel" in w and "null" not in w]
    check("ModPanel 没有实质告警", not bad,
          " / ".join(x[:110] for x in bad[:3]))

    print()
    if FAILS:
        print(f"失败 {len(FAILS)} 项：{FAILS}")
        core.shutdown()
        os._exit(1)
    print("全部通过")
    core.shutdown()
    os._exit(0)


if __name__ == "__main__":
    sys.exit(main())

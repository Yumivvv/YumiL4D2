# -*- coding: utf-8 -*-
"""「翻译一直显示正在翻译中但不出内容」的回归。

## 用户报的

> 修复翻译功能一直用不了的问题，显示正在翻译中但是一直不出内容

## 两个真实根因（都复现过）

### 1. MyMemory 不带 `de=` 参数必然 429

MyMemory 的匿名配额按**共享 IP 池**算，这个池早被用光了。
实测同一句话：

    de=app@example.com   status=200  该模组将AK-47替换为一把未来风格的步枪。
    de=(空)              HTTP 429

而原来代码里**没有 `de`**，所以所有人用都是「免费额度用完了」。
兜底的 transmart 又连不上（TCP 超时）→ 翻译彻底不可用。

### 2. `_translating` 会永久卡死

它是「同一时刻只翻一个」的互斥标志，却**只靠 worker 自己复位**：

- `WN.translate` 内部串行试两个接口，最坏 30 秒+
- 这期间用户再点别的 MOD，会被 `if self._translating: return` **静默丢弃**
  —— 界面那边已经把自己置成「翻译中」，却永远等不到信号
- 万一 worker 抛异常或卡在网络栈里，这个标志永久为 True，
  **之后所有翻译都失效**

修法：请求序号 + 12 秒硬超时。超时强制复位并如实回报，
后续翻译不受影响。

## 本测试盯什么

1. MyMemory 的请求里**必须带 `de` 参数**
2. 真翻译能成功（联网时）
3. **超时兜底**：底层卡死时 12 秒内必须收尾 + 发失败信号 + 复位标志
4. **超时后还能再翻**（不被卡住的标志挡住）
5. 连点两次时，后一次不被静默丢弃
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

from guard import protect_user_data  # noqa: E402

protect_user_data(verbose=False)

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import app.modmanager as MM  # noqa: E402
import app.workshop_net as WN  # noqa: E402

FAILS: list[str] = []


def check(name, ok, extra=""):
    print(("  ok   " if ok else "  FAIL ") + name + (("  " + str(extra)) if extra else ""))
    if not ok:
        FAILS.append(name)


def wait_ms(app, ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def main() -> int:
    app = QApplication([])

    # ---------------------------------------------------- 1. de 参数
    print("=== 1. MyMemory 请求必须带 de 参数 ===")
    check("有 MYMEMORY_DE 常量", hasattr(WN, "MYMEMORY_DE"),
          getattr(WN, "MYMEMORY_DE", None))
    check("de 是个邮箱样式",
          "@" in str(getattr(WN, "MYMEMORY_DE", "")),
          getattr(WN, "MYMEMORY_DE", ""))
    src = open(os.path.join(ROOT, "app", "workshop_net.py"),
               encoding="utf-8").read()
    check("★ 请求里带上了 de", '"de": MYMEMORY_DE' in src
          or "'de': MYMEMORY_DE" in src,
          "urlencode 里没有 de")

    # ---------------------------------------------------- 2. 真翻译
    print("=== 2. 联网时真的能翻出来 ===")
    text = "This mod replaces the AK-47 with a futuristic rifle."
    t0 = time.time()
    res = WN.translate(text, "zh", timeout=12.0)
    cost = time.time() - t0
    print(f"  耗时 {cost:.1f}s   ok={res.get('ok')}   provider={res.get('provider')}")
    if res.get("ok"):
        check("翻译成功", True)
        check("译文是中文",
              any("\u4e00" <= ch <= "\u9fff" for ch in res.get("text", "")),
              (res.get("text") or "")[:40])
        check("没超过 12 秒", cost < 15, f"{cost:.1f}s")
    else:
        print(f"  [skip] 当前网络翻不出去：{str(res.get('error'))[:80]}")

    # ------------------------------------------- 3. 超时兜底
    print("=== 3. 底层卡死时，12 秒必须收尾（不能永远「正在翻译中」）===")
    mgr = MM.ModManager()
    got: list = []
    mgr.translationReady.connect(lambda r: got.append(r))

    orig = WN.translate

    def stuck(*a, **k):
        time.sleep(90)                      # 模拟网络栈卡死
        return {"ok": False, "text": "", "error": "不该走到这里"}

    WN.translate = stuck
    try:
        mgr.translateTextAsync("Some english text here")
        check("发起后 _translating 为 True", mgr._translating is True)

        wait_ms(app, 14000)                 # 超时是 12 秒，等 14 秒

        check("★ 超时后 _translating 复位", mgr._translating is False,
              mgr._translating)
        check("★ 超时后发出了信号", len(got) >= 1, len(got))
        if got:
            check("★ 信号里带明确的失败原因", got[0].get("ok") is False
                  and "超时" in str(got[0].get("error") or ""),
                  str(got[0].get("error"))[:70])
    finally:
        WN.translate = orig

    # ------------------------------------------- 4. 超时后还能再翻
    print("=== 4. 超时之后还能正常翻译（标志没卡死）===")
    got.clear()
    mgr.translateTextAsync("This mod adds a new survivor.")
    # 翻译是异步的，等它回来（最多 15 秒）
    deadline = time.time() + 15
    while time.time() < deadline and not got:
        wait_ms(app, 300)
    check("★ 超时后第二次翻译收到信号", len(got) >= 1, len(got))
    if got:
        print(f"  结果: ok={got[0].get('ok')} "
              f"text={str(got[0].get('text'))[:40]}")
    check("★ _translating 又复位了", mgr._translating is False)

    # ------------------------------------------- 5. 连点不被静默丢弃
    print("=== 5. 连点两次，后一次不被静默丢弃 ===")
    got.clear()
    WN.translate = stuck
    try:
        mgr.translateTextAsync("First text that will get stuck")
        wait_ms(app, 200)
        check("第一次在进行中", mgr._translating is True)

        # 第二次：不能像老代码那样静默 return，要接力最新请求
        WN.translate = orig
        mgr.translateTextAsync("Second text, should win")
        wait_ms(app, 200)
        # 第二次能发起（序号递增），最终应该有结果回来
        deadline = time.time() + 15
        while time.time() < deadline and not got:
            wait_ms(app, 300)
        check("★ 第二次请求没有被静默丢弃（收到了结果）",
              len(got) >= 1, len(got))
    finally:
        WN.translate = orig

    print()
    if FAILS:
        print(f"失败 {len(FAILS)} 项：{FAILS}")
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())

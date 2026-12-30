"""Write the "Tap or swipe" challenge, in English and Chinese, from tap_or_swipe.csv.

    python studies/make_pack.py

The table holds the averages of a study with 20 high school students. Every number in
the challenge is calculated from it here.
"""
import csv
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
rows = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(open(HERE / "tap_or_swipe.csv"))]
bits = lambda r: math.log2(r["distance_cm"] / r["width_cm"] + 1)
mean = lambda k: sum(r[k] for r in rows) / len(rows)


def line(key):
    mx, my = sum(map(bits, rows)) / 9, mean(key)
    slope = sum((bits(r) - mx) * (r[key] - my) for r in rows) / sum((bits(r) - mx) ** 2 for r in rows)
    return round(my - slope * mx), round(slope)


(tap_a, tap_b), (swipe_a, swipe_b) = line("tap_ms"), line("swipe_ms")
less = round(100 * (1 - mean("swipe_ms") / mean("tap_ms")), 1)
small = [r for r in rows if r["width_cm"] == 0.5]
curve = lambda key: [[r["distance_cm"], r[key]] for r in small]
hardest = round(bits(max(rows, key=bits)), 2)
one_in = 100 / (mean("swipe_errors_percent") - mean("tap_errors_percent"))
assert (tap_a, tap_b, swipe_a, swipe_b, less, hardest) == (335, 161, 417, 69, 19.1, 3.7) and 380 < one_in < 420
assert all(r["swipe_ms"] < r["tap_ms"] for r in rows)
T = lambda en, zh: (en, zh)
SOURCE = T("Averages of 20 students aged 15–17", "20 名 15–17 岁学生的平均值")


def choice(id, prompt, options, answer, explain, **extra):
    return {"type": "choice", "id": id, "prompt": prompt, "answer": answer, "explain": explain, **extra,
            "options": [{"id": o[0], "text": o[1], **({"feedback": o[2]} if len(o) > 2 else {})} for o in options]}


def chart(title, **extra):
    return {"type": "trace", "title": title, "x_label": T("distance to the target, cm", "到目标的距离（厘米）"), "y_label": T("time on the glass, ms", "接触屏幕的时间（毫秒）"), "source": SOURCE, **extra}


text = lambda en, zh, **extra: {"type": "text", "body": T(en, zh), **extra}
days = [
    {"id": "glass", "title": T("Which one is quicker?", "哪一个更快？"), "minutes": 7, "blocks": [
        text("20 high school students did two things on the same phone, again and again. They **tapped** a target, or they put a finger down at a start point and **swiped** to it.\n\nTargets were 0.5, 1 or 1.5 cm wide, and 2, 4 or 6 cm away. An app timed each touch, from finger down to finger up.",
             "20 名高中生在同一部手机上反复做两件事：**点击**目标，或者把手指放在起点，再**滑动**到目标。\n\n目标宽 0.5、1 或 1.5 厘米，距离 2、4 或 6 厘米。app 记录每次触碰的时间：从手指按下到抬起。"),
        choice("glass-guess", T("Averaged over everything, which touch was shorter?", "总体平均，哪一种触碰的时间更短？"),
               [("tap", T("The tap", "点击"), T("Most people guess this. Look at what the clock measures: finger down to finger up.", "大多数人会这样猜。想想计时的是什么：从手指按下到抬起。")), ("swipe", T("The swipe", "滑动")), ("same", T("No real difference", "差不多"), T("The gap was more than a tenth of a second.", "差距超过十分之一秒。"))],
               "swipe", T(f"Swipes took {mean('swipe_ms'):.0f} ms and taps {mean('tap_ms'):.0f} ms. The swipe was shorter in all 9 combinations of size and distance.", f"滑动平均 {mean('swipe_ms'):.0f} 毫秒，点击 {mean('tap_ms'):.0f} 毫秒。在 9 种大小和距离的组合里，滑动每次都更短。")),
        {"type": "number", "id": "glass-percent", "prompt": T(f"Taps took {mean('tap_ms'):.0f} ms and swipes {mean('swipe_ms'):.0f} ms. By what percentage was the swipe shorter?", f"点击 {mean('tap_ms'):.0f} 毫秒，滑动 {mean('swipe_ms'):.0f} 毫秒。滑动的时间短了百分之几？"), "answer": less, "tolerance": 0.3, "unit": "%", "after": "glass-guess",
         "hint": T("Compare the difference with the tap, not with the swipe.", "用差值除以点击的时间，不是滑动的时间。"), "explain": T(f"(717 − 580) ÷ 717 ≈ {less}%.", f"(717 − 580) ÷ 717 ≈ {less}%。")},
        choice("glass-clock", T("So should every button become a swipe? The clock starts when the finger touches the glass. What does it miss?", "那么所有按钮都该改成滑动吗？计时从手指碰到屏幕开始。它漏掉了什么？"),
               [("lift", T("The finger lifting off at the end", "最后手指抬起"), T("That is when the clock stops, for both.", "那正是两种动作停止计时的时刻。")), ("travel", T("The finger moving to the target before a tap", "点击之前，手指移动到目标的过程")), ("none", T("Nothing important", "没有漏掉重要的东西"), T("Where is the finger just before a tap? And just before a swipe ends?", "点击之前手指在哪里？滑动结束之前呢？"))],
               "travel", T("A tap travels through the air before the clock starts. A swipe travels on the glass, while it runs. So this study shows time on the glass, not which one gets you there first. A fair race needs one starting signal for both.", "点击时，手指在空中移动，还没开始计时；滑动时，手指在屏幕上移动，已经在计时。所以这项研究说明的是接触屏幕的时间，不是谁先到达。要公平比较，两种动作得用同一个开始信号。"), after="glass-guess"),
    ]},
    {"id": "hard", "title": T("What makes a target hard?", "什么样的目标更难？"), "minutes": 8, "blocks": [
        text("Small and far is hard. Big and near is easy. Paul Fitts put both into one number in 1954:\n\n> difficulty in bits = log₂(distance ÷ width + 1)",
             "又小又远就难，又大又近就容易。1954 年，Paul Fitts 把两者合成一个数：\n\n> 难度（bits）= log₂(距离 ÷ 宽度 + 1)"),
        {"type": "number", "id": "hard-bits", "prompt": T("The hardest target was 0.5 cm wide and 6 cm away. How many bits is that?", "最难的目标宽 0.5 厘米，距离 6 厘米。难度是多少 bits？"), "answer": hardest, "tolerance": 0.05, "unit": "bits",
         "hint": T("6 ÷ 0.5 + 1 = 13. On a calculator: ln 13 ÷ ln 2.", "6 ÷ 0.5 + 1 = 13。计算器上按 ln 13 ÷ ln 2。"), "explain": T("log₂ 13 ≈ 3.70. The easiest target, 1.5 cm wide and 2 cm away, is only 1.22.", "log₂ 13 ≈ 3.70。最容易的目标宽 1.5 厘米、距离 2 厘米，只有 1.22。")},
        chart(T("The smallest target, 0.5 cm wide", "最小的目标，宽 0.5 厘米"), points=curve("swipe_ms"), label=T("swipe", "滑动"), second={"label": T("tap", "点击"), "points": curve("tap_ms")}),
        choice("hard-slope", T("Which one suffers more as the target gets farther away?", "目标越远，哪一种受影响更大？"),
               [("tap", T("The tap", "点击")), ("swipe", T("The swipe", "滑动"), T("Compare how much each line rises from 2 to 6 cm.", "比较两条线从 2 到 6 厘米各升高了多少。")), ("both", T("Both the same", "一样"), T("One line rises by about 70 ms, the other by about 200.", "一条线升高约 70 毫秒，另一条约 200 毫秒。"))],
               "tap", T(f"Over all 9 targets, each extra bit cost a tap {tap_b} ms and a swipe {swipe_b} ms.", f"在全部 9 种目标上，难度每增加 1 bit，点击多花 {tap_b} 毫秒，滑动多花 {swipe_b} 毫秒。")),
        {"type": "explore", "id": "hard-design", "prompt": T(f"Design a button that is at least 4 cm away and still takes 600 ms or less to tap. This uses the line fitted to the students' taps: {tap_a} + {tap_b} × bits.", f"设计一个按钮：距离至少 4 厘米，点击时间不超过 600 毫秒。这里用的是学生点击数据的拟合直线：{tap_a} + {tap_b} × 难度。"),
         "sliders": [{"name": "D", "label": T("distance", "距离"), "min": 2, "max": 6, "step": 0.5, "start": 6, "unit": T("cm", "厘米")}, {"name": "W", "label": T("width", "宽度"), "min": 0.5, "max": 3, "step": 0.1, "start": 0.5, "unit": T("cm", "厘米")}],
         "outputs": [{"name": "ms", "label": T("predicted tap", "预测点击时间"), "formula": f"{tap_a} + {tap_b} * ln(D / W + 1) / ln(2)", "unit": T("ms", "毫秒"), "decimals": 0}, {"name": "far", "label": T("distance", "距离"), "formula": "D", "unit": T("cm", "厘米"), "decimals": 1}],
         "goals": [{"output": "ms", "min": 0, "max": 600}, {"output": "far", "min": 4, "max": 6}], "hint": T("Only the ratio of distance to width matters.", "只有距离和宽度的比值重要。"),
         "explain": T("The button has to be about half as wide as it is far away. The study only tested widths up to 1.5 cm, so wider buttons are a prediction, not a measurement.", "按钮的宽度大约要有距离的一半。研究只测到 1.5 厘米宽，所以更宽的按钮是预测，不是测量结果。")},
        choice("hard-errors", T("Swipes missed 3.1% of the time and taps 2.8%. What does that mean in use?", "滑动的错误率是 3.1%，点击是 2.8%。实际用起来差多少？"),
               [("lot", T("Swipes miss about 1 time in 3 more", "滑动大约每 3 次多错 1 次"), T("That mixes up 0.3 percentage points with 30%.", "这是把 0.3 个百分点当成了 30%。")), ("few", T("About 1 more miss in 400 movements", "大约每 400 次多错 1 次")), ("none", T("Nothing, they are the same", "没有差别"), T("Swipes missed more often in 8 of the 9 conditions, and never less.", "9 种条件里有 8 种滑动错得更多，没有一种更少。"))],
               "few", T("The gap is small but it kept showing up: in 8 of the 9 conditions swipes missed more, and in 1 they were equal.", "差距很小，但一直存在：9 种条件里有 8 种滑动错得更多，1 种一样。")),
    ]},
]
pack = {"format": 1, "id": T("tap-or-swipe", "tap-or-swipe-zh"), "version": 1, "title": T("Tap or swipe", "点击还是滑动"),
        "summary": T("Two short days with a real experiment: 20 high school students, one phone, and a surprise about which touch is shorter.", "用 2 天看一个真实的实验：20 名高中生、一部手机，以及一个让人意外的结果。"),
        "language": T("en", "zh"), "level": "beginner", "topics": ["experiments", "design", "math"], "authors": ["Relay project"], "license": "CC-BY-4.0",
        "notes": T("Data: averages from a student study with 20 participants aged 15–17, planned as 180 trials each, about 5% removed as outliers. One phone, a Samsung Galaxy S21. Written with AI assistance (Claude); the numbers are calculated from the study's table.",
                   "数据：一项学生研究的平均值，20 名 15–17 岁的参与者，每人计划 180 次，约 5% 作为异常值去除。使用一部 Samsung Galaxy S21。由 AI（Claude）协助撰写和翻译，数字由研究的表格计算得出。"), "days": days}


def pick(v, i):
    if isinstance(v, tuple):
        return pick(v[i], i)
    if isinstance(v, dict):
        return {k: pick(x, i) for k, x in v.items()}
    return [pick(x, i) for x in v] if isinstance(v, list) else v


for i in (0, 1):
    out = pick(pack, i)
    if i:
        out["adapted_from"] = "tap-or-swipe v1, Relay project, CC-BY-4.0"
    folder = HERE.parent / "packs" / out["id"]
    folder.mkdir(exist_ok=True)
    (folder / "pack.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

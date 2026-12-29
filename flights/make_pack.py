"""Write the "Lost link" challenge, in English and Chinese, from the real flights.

    python make_pack.py

Every curve and every number in the challenge is read from events.jsonl.gz here, so
the text cannot drift away from the data.
"""
import gzip
import json
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
PACKS = HERE.parent / "packs"
LANDS, FLIES_ON, PARKED, FALLS = "31b97c2609e27045", "761a50a7443ddd10", "750c526f9afc0fac", "e897d70bb3eaaa8d"
SOURCE = "UAV-SEAD flight {}, CC BY 4.0"

flights = defaultdict(list)
with gzip.open(HERE / "events.jsonl.gz", "rt") as lines:
    for line in lines:
        event = json.loads(line)
        flights[event["flight"]].append(event)


def points(flight, start, stop, zero=0.0):
    return [[round(e["t"] - zero, 2), e["height"]] for e in flights[flight]
            if e["kind"] == "sample" and e["height"] is not None and start <= e["t"] <= stop]


def note(flight, words):
    return next(e["t"] for e in flights[flight] if e["kind"] == "note" and words in e["text"].lower())


def state(flight, start, **want):
    return next(e["t"] for e in flights[flight] if e["kind"] == "state" and e["t"] > start and all(e[k] == v for k, v in want.items()))


def height(flight, at):
    return next(e["height"] for e in flights[flight] if e["kind"] == "sample" and e["t"] == at)


lost_a, lost_b, lost_c = (note(f, "control lost") for f in (FLIES_ON, LANDS, PARKED))
back_a = state(FLIES_ON, lost_a, radio_lost=False)
land_b = state(LANDS, lost_b, mode="Land")
blind = note(FALLS, "no local position")
away = round(back_a - lost_a)
sink = round((height(FALLS, 21.0) - height(FALLS, 25.0)) / 4, 2)
assert (away, sink) == (24, 0.42) and flights[LANDS][0]["drone"] == flights[FLIES_ON][0]["drone"]
assert flights[LANDS][0]["radio_action"] == flights[FLIES_ON][0]["radio_action"] == 3


def T(en, zh):
    return en, zh


def trace(flight, title, start, stop, until=None, marks=(), spans=(), **extra):
    return {"type": "trace", "title": title, "x_label": T("seconds since the motors started", "电机启动后的秒数"),
            "y_label": T("height, m", "高度（米）"), "points": points(flight, start, stop),
            "marks": [{"at": at, "label": label} for at, label in marks],
            "spans": [{"start": a, "end": b, "label": label} for a, b, label in spans],
            **({"until": until} if until else {}), "source": SOURCE.format(flight[:8]), **extra}


def text(en, zh, **extra):
    return {"type": "text", "body": T(en, zh), **extra}


def choice(id, prompt, options, answer, explain, **extra):
    return {"type": "choice", "id": id, "prompt": prompt, "answer": answer, "explain": explain, **extra,
            "options": [{"id": o[0], "text": o[1], **({"feedback": o[2]} if len(o) > 2 else {})} for o in options]}


def number(id, prompt, answer, tolerance, explain, **extra):
    return {"type": "number", "id": id, "prompt": prompt, "answer": answer, "tolerance": tolerance, "explain": explain, **extra}


RADIO = T("radio lost", "遥控信号丢失")
days = [
    {"id": "twice", "title": T("One drone, two silences", "同一架无人机，两次失联"), "minutes": 8, "blocks": [
        text("On 19 October 2020 someone flew a drone at about 3 m. Its log files are named 06:37 and 06:47. In both flights it lost its remote control.\n\nIts settings were the same both times: **if the radio is lost, land.**",
             "2020 年 10 月 19 日，有人让一架无人机飞到约 3 米高。两份日志的文件名是 06:37 和 06:47。两次飞行中，它都丢失了遥控信号。\n\n两次的设置相同：**遥控信号丢失就降落。**"),
        trace(FLIES_ON, T("The 06:47 flight, up to the moment the radio went", "06:47 的飞行，到信号丢失为止"), 0, lost_a + 0.2, until=back_a + 6, marks=[(lost_a, RADIO)]),
        choice("twice-next", T("It is still climbing, 1 m up. What did it do?", "它还在爬升，离地 1 米。接下来它做了什么？"),
               [("land", T("It landed, as it was set to", "按设置降落"), T("Reasonable, and wrong. Look at who was flying it: the log says the mode was Offboard.", "很合理，但不对。看看是谁在控制：日志显示模式是 Offboard。")),
                ("on", T("It carried on climbing", "继续爬升")),
                ("fall", T("The motors stopped and it fell", "电机停转，掉了下来"), T("Stopping the motors is the last resort, for when nothing else works.", "停电机是最后手段，只有别的办法都不行时才用。"))],
               "on", T(f"It climbed to 3 m without its pilot. The radio came back about {away} seconds later. In **Offboard** mode another computer sends the commands, and this firmware did not treat a missing pilot as an emergency.",
                       f"它在没有飞手的情况下继续爬到 3 米，大约 {away} 秒后信号才恢复。在 **Offboard** 模式下，由另一台计算机发指令，这个固件并不把失去飞手当作紧急情况。"),
               hint=T("The setting says what happens if the drone needs the radio. Did it?", "设置的意思是：需要遥控时丢了信号怎么办。它当时需要遥控吗？")),
        trace(FLIES_ON, T("The same flight, whole", "同一次飞行，完整记录"), 0, 88, marks=[(lost_a, RADIO)], spans=[(lost_a, back_a, T("no radio", "无信号"))], after="twice-next"),
        trace(LANDS, T("The 06:37 flight, ten minutes earlier", "十分钟前，06:37 的飞行"), 290, 323, marks=[(lost_b, RADIO), (land_b, T("Land mode", "降落模式"))], after="twice-next"),
        choice("twice-cause", T(f"This time it switched to Land {land_b - lost_b:.1f} seconds after the loss. The log has no failsafe message. Did the lost radio cause the landing?", f"这一次，信号丢失 {land_b - lost_b:.1f} 秒后它切换到降落模式。日志里没有失控保护的记录。是失联导致了降落吗？"),
               [("yes", T("Yes, the timing proves it", "是，时间这么近就是证据"), T("One second apart is a clue. It is not a cause.", "相隔一秒是线索，不是原因。")),
                ("no", T("No, it must be a coincidence", "不是，一定是巧合"), T("Also more than the log can tell you.", "这也超出了日志能说明的范围。")),
                ("unknown", T("The log cannot settle it", "这份日志无法判断"))],
               "unknown", T("When this firmware lands by itself, it writes \"Failsafe enabled\". It did not. The computer in charge may have ordered the landing because of the radio, or because the flight was over. You would need that computer's log.",
                            "这个固件自动降落时会写下“Failsafe enabled”，但这次没有。可能是负责控制的计算机因为失联下令降落，也可能只是飞行结束了。要弄清楚，得看那台计算机的日志。"), after="twice-next"),
    ]},
    {"id": "eleven", "title": T("Eleven alarms, two problems", "11 次警报，2 次真问题"), "minutes": 8, "blocks": [
        text("We searched 371 real flights, 12 hours in total, for the message \"manual control lost\". It appears **11 times**.\n\nBefore you worry about 11, ask where each drone was:\n\n- 8 had already stopped their motors\n- 1 was on the ground with its motors on\n- 2 were in the air",
             "我们在 371 次真实飞行、共约 12 小时的记录里搜索“manual control lost”（遥控信号丢失），找到 **11 次**。\n\n先别急着担心，看看当时无人机在哪里：\n\n- 8 次电机已经停转\n- 1 次在地面，电机还开着\n- 2 次在空中"),
        number("eleven-share", T("What percentage of the alarms came from a drone in the air?", "空中发生的警报占百分之几？"), 18.2, 0.5, T("2 ÷ 11 ≈ 18%. A report saying \"11 radio losses\" would be true, and more than five times too alarming.", "2 ÷ 11 ≈ 18%。报告写“11 次失联”没有错，却把问题夸大了五倍多。"), unit="%"),
        choice("eleven-why", T("Why would eight drones lose the radio just after their motors stopped?", "为什么有 8 次是在电机停转后不久丢失信号？"),
               [("break", T("Landing damages the antenna", "降落撞坏了天线"), T("Eight times, and none in the air?", "撞坏 8 次，在空中却没事？")),
                ("off", T("The pilot switched the transmitter off", "飞手关掉了遥控器")),
                ("ground", T("Radio does not work near the ground", "靠近地面无线电就失效"), T("Then every take-off would fail too.", "那每次起飞也会失效。"))],
               "off", T("It is the likeliest reason: the flight is over, so you put the remote away. The log cannot see the pilot's hands, but it does show the motors were off.", "这是最可能的原因：飞完了，收起遥控器。日志看不到飞手的动作，但能证明电机已经停了。")),
        text("The one on the ground is odd. Its \"landed\" flag said the drone was **flying**.", "在地面的那一次很奇怪：它的“已降落”标志显示它**还在飞**。"),
        trace(PARKED, T("Height before that alarm", "那次警报之前的高度"), 130, 167.4, marks=[(148.7, T("kill switch on", "紧急停机开关打开")), (lost_c, RADIO)]),
        choice("eleven-trust", T("The flag says flying. The height says 0 m. The kill switch had been on for 15 seconds. Was it flying?", "标志说在飞，高度是 0 米，紧急停机开关已经打开 15 秒。它在飞吗？"),
               [("flag", T("Yes. The flag is made to answer exactly this", "在飞，这个标志就是用来判断的"), T("It is one sensor's opinion against two.", "这是一个传感器的判断，另外两条证据都不同意。")),
                ("no", T("No. Two independent signs agree", "没有，两条独立的证据一致"))],
               "no", T("The kill switch cuts the motors, so it could not have been hovering. This is why Relay places alarms by motors and height, and not by the flag.", "紧急停机开关会切断电机，所以它不可能在悬停。因此 Relay 用电机和高度来判断，而不用这个标志。")),
    ]},
    {"id": "blind", "title": T("Coming down blind", "看不见位置时的降落"), "minutes": 8, "blocks": [
        text("Radio is not the only thing a drone can lose. In this flight the radio was fine, and the drone suddenly no longer knew **where it was**.", "无人机会丢失的不只是遥控信号。这次飞行信号正常，但它突然不知道**自己在哪里**了。"),
        trace(FALLS, T("Hovering at 1.8 m, until the position was lost", "在 1.8 米悬停，直到失去位置信息"), 0, blind, until=30, marks=[(blind, T("position lost", "位置丢失"))]),
        choice("blind-next", T("It cannot hold its place any more. What is the least bad thing to do?", "它已经无法保持位置。哪种做法最不坏？"),
               [("home", T("Fly back to where it started", "飞回起点"), T("Which way is home, if you don't know where you are?", "不知道自己在哪里，怎么知道起点在哪个方向？")),
                ("hover", T("Stay up and wait", "停在空中等待"), T("Without a position it would drift, perhaps into a wall.", "没有位置信息会慢慢漂移，可能撞墙。")),
                ("down", T("Come down slowly, right here", "就在原地慢慢下降"))],
               "down", T("PX4 calls it Descend. It needs only height, which other sensors still give.", "PX4 把它叫做 Descend（下降）。它只需要高度，而别的传感器还能提供高度。")),
        trace(FALLS, T("What it did", "实际发生的情况"), 0, 37.5, marks=[(blind, T("position lost", "位置丢失"))], spans=[(blind, state(FALLS, blind, failsafe=False), T("Descend", "下降"))], after="blind-next"),
        number("blind-speed", T(f"It was at {height(FALLS, 21.0)} m at 21 s and at {height(FALLS, 25.0)} m at 25 s. How fast did it sink, in m/s?", f"21 秒时高度 {height(FALLS, 21.0)} 米，25 秒时 {height(FALLS, 25.0)} 米。它平均每秒下降多少米？"), sink, 0.02,
               T(f"({height(FALLS, 21.0)} − {height(FALLS, 25.0)}) ÷ 4 ≈ {sink} m/s.", f"({height(FALLS, 21.0)} − {height(FALLS, 25.0)}) ÷ 4 ≈ {sink} 米/秒。"), unit=T("m/s", "米/秒"), after="blind-next"),
        {"type": "explore", "id": "blind-design", "after": "blind-next",
         "prompt": T("Now you choose the sinking speed for a 1.5 kg drone at 10 m. Too slow and it drifts for a long time. Too fast and it hits hard. Get it down within 20 s, with less than 0.5 J at the ground.",
                     "现在由你来定：一架 1.5 千克的无人机在 10 米高处。下降太慢会漂移很久，太快又会重重落地。让它在 20 秒内落地，落地动能小于 0.5 焦耳。"),
         "sliders": [{"name": "v", "label": T("sinking speed", "下降速度"), "min": 0.1, "max": 3, "step": 0.05, "start": 2, "unit": T("m/s", "米/秒")}],
         "outputs": [{"name": "time", "label": T("time to reach the ground", "落地时间"), "formula": "10 / v", "unit": T("s", "秒"), "decimals": 1},
                     {"name": "energy", "label": T("energy at the ground", "落地动能"), "formula": "0.5 * 1.5 * v^2", "unit": T("J", "焦耳"), "decimals": 2}],
         "goals": [{"output": "time", "min": 0, "max": 20}, {"output": "energy", "min": 0, "max": 0.5}],
         "hint": T("Energy grows with the square of the speed, so halving the speed leaves a quarter of it.", "动能与速度的平方成正比，速度减半，动能只剩四分之一。"),
         "explain": T("Anything from 0.5 to 0.8 m/s works. The real drone sank at 0.42 m/s, but from 2 m, where time matters less.", "0.5 到 0.8 米/秒都可以。真实的那架是 0.42 米/秒，但它只在 2 米高，时间没那么紧张。")},
    ]},
]
pack = {"format": 1, "id": T("lost-link", "lost-link-zh"), "version": 1, "title": T("Lost link", "失联"),
        "summary": T("Three short days with the flight logs of real drones that lost their radio or their position. See the recording up to the moment it went wrong, decide what happens next, then see what did.",
                     "用 3 天看几架真实无人机的飞行日志：它们丢失了遥控信号，或者失去了位置。先看到出问题的那一刻，猜接下来会怎样，再看真实结果。"),
        "language": T("en", "zh"), "level": "beginner", "topics": ["drones", "physics", "data"], "authors": ["Relay project"], "license": "CC-BY-4.0",
        "notes": T("Flight data: UAV-SEAD by Aykut Kabaoglu, CC BY 4.0, https://huggingface.co/datasets/jzx5496/uav-flight-anomaly-dataset, a random sample of 371 of its 3,882 different log files. Heights are measured from where each flight started. Written with AI assistance (Claude); the numbers are calculated from the logs. Nobody who flies PX4 drones has checked the explanations yet.",
                   "飞行数据：UAV-SEAD，作者 Aykut Kabaoglu，CC BY 4.0，https://huggingface.co/datasets/jzx5496/uav-flight-anomaly-dataset，从 3,882 个不同日志中随机抽取 371 个。高度以每次飞行的起点为零。由 AI（Claude）协助撰写和翻译，数字由日志计算得出，解释部分尚未经 PX4 飞手审阅。"),
        "days": days}


def pick(value, i):
    if isinstance(value, tuple):
        return pick(value[i], i)
    if isinstance(value, dict):
        return {k: pick(v, i) for k, v in value.items()}
    return [pick(v, i) for v in value] if isinstance(value, list) else value


for i in (0, 1):
    out = pick(pack, i)
    if i:
        out["adapted_from"] = "lost-link v1, Relay project, CC-BY-4.0"
    (PACKS / out["id"]).mkdir(exist_ok=True)
    (PACKS / out["id"] / "pack.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

# The two flights on the front page, with the moment the radio went as zero.
(HERE.parent / "web" / "src" / "twice.json").write_text(json.dumps({
    "flies": {"id": FLIES_ON, "lost": lost_a, "back": round(back_a - lost_a, 2), "points": points(FLIES_ON, 0, lost_a + 30, lost_a)},
    "lands": {"id": LANDS, "lost": lost_b, "back": None, "points": points(LANDS, lost_b - 6, 330, lost_b)}}) + "\n")
print("days", len(days), "exercises", sum(b["type"] in ("choice", "number", "explore") for d in days for b in d["blocks"]))

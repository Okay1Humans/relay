"""A simulated drone, for testing how Relay behaves in states nobody wants to cause on purpose.

    drone = Vehicle()
    drone.arm().fly("Offboard", height=3).wait(10)
    drone.lose_radio().wait(5)
    assert drone.mode == "Offboard"        # a computer is flying; the radio is not its boss
    drone.lose_computer().wait(1)
    assert drone.mode == "Land"            # now nobody is left

It writes the same events as extract.py does for real flights. The failsafe rules are a
small part of PX4's, for the firmware in the sample (1.7 to 1.13). test_vehicle.py
compares them with what the real drones did.
"""
from dataclasses import dataclass, field

PILOT = {"Manual", "Altitude", "Position", "Stabilized", "Acro"}  # modes that need a pilot's sticks
NEEDS_POSITION = {"Position", "Offboard", "Takeoff", "Land", "Hold", "Return", "Mission"}
RADIO_ACTION = {1: "Hold", 2: "Return", 3: "Land"}  # NAV_RCL_ACT
CLIMB, SINK, STEP = 1.0, 0.7, 0.5  # m/s, m/s, s


def on_radio_loss(mode: str, armed: bool, action: int) -> str | None:
    """The mode a drone switches to by itself when the radio goes, or None if it carries on."""
    return RADIO_ACTION.get(action) if armed and mode in PILOT else None


@dataclass
class Vehicle:
    name: str = "simulated-1"
    radio_action: int = 3
    battery: float = 0.9
    drain: float = 0.0005  # per second; the sample's real drones used about this much
    mode: str = "Manual"
    armed: bool = False
    radio: bool = True
    computer: bool = True
    position: bool = True
    failsafe: bool = False
    height: float = 0.0
    target: float = 0.0
    t: float = 0.0
    landed_flag_stuck: bool = False  # real drones do this: the flag says "flying" on the ground
    events: list[dict] = field(default_factory=list)
    truth: dict = field(default_factory=lambda: {"air": 0, "ground": 0, "off": 0})
    _state: dict | None = None
    _sampled: float = -1

    def _add(self, kind: str, **data):
        self.events.append({"flight": self.name, "kind": kind, "t": round(self.t, 2), "n": len(self.events), **data})

    def _report(self):
        landed = self.height <= 0.01 and not self.landed_flag_stuck
        now = {"mode": self.mode, "armed": self.armed, "failsafe": self.failsafe, "radio_lost": not self.radio,
               "link_lost": False, "landed": landed}
        if now != self._state:
            self._add("state", **now)
            self._state = now

    def _sample(self):
        self._add("sample", battery=round(self.battery, 3), volts=round(12 + 4.8 * self.battery, 2), height=round(self.height, 2))
        self._sampled = self.t

    def _fail(self, mode: str, why: str):
        self.mode, self.failsafe = mode, True
        self._add("note", text=f"Failsafe enabled: {why}")

    def arm(self):
        self.armed = True
        self._report()
        self._sample()
        return self

    def fly(self, mode: str, height: float):
        self.mode, self.target, self.failsafe = mode, height, False
        self._report()
        return self

    def lose_radio(self):
        if self.radio:
            self._sample()  # what the drone knew at that moment
            self.radio = False
            self.truth["off" if not self.armed else "ground" if self.height < 0.3 else "air"] += 1
            self._add("note", text="Manual control lost")
            if new := on_radio_loss(self.mode, self.armed, self.radio_action):
                self._fail(new, "no RC")
            self._report()
        return self

    def find_radio(self):
        self.radio = True
        self._report()
        return self

    def lose_computer(self):
        self.computer = False
        if self.armed and self.mode == "Offboard":
            self._fail("Position" if self.radio and self.position else "Altitude" if self.radio
                       else "Land" if self.position else "Descend", "no offboard")
        self._report()
        return self

    def lose_position(self):
        self.position = False
        if self.armed and self.mode in NEEDS_POSITION:
            self._fail("Descend", "no local position")
        self._report()
        return self

    def stop_motors(self):
        self.armed = False
        self._report()
        return self

    def wait(self, seconds: float):
        for _ in range(round(seconds / STEP)):
            self.t += STEP
            if self.armed:
                self.battery = max(0, self.battery - self.drain * STEP)
                goal = 0 if self.mode in ("Land", "Descend") else self.target
                self.height = min(goal, self.height + CLIMB * STEP) if goal > self.height else max(goal, self.height - SINK * STEP)
                if self.mode in ("Land", "Descend") and self.height == 0:
                    self.armed = False
            else:
                self.height = 0.0
            if self.t - self._sampled >= 1:
                self._sample()
            self._report()
        return self

    def log(self) -> list[dict]:
        """Every event of the flight, numbered the way a finished log is."""
        begin = {"flight": self.name, "kind": "begin", "t": 0.0, "firmware": "simulated", "length": max(self.t, STEP),
                 "radio_action": self.radio_action}
        end = {"flight": self.name, "kind": "end", "t": round(self.t, 2)}
        return [{**e, "n": n} for n, e in enumerate([begin, *self.events, end])]

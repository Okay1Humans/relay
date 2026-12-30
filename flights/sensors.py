"""Every motion-sensor reading of the raw flights, as Parquet: python sensors.py (needs fetch.py first)"""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from pyulog import ULog

HERE = Path(__file__).resolve().parent
OUT = HERE / "work" / "sensors"


def convert(path: Path) -> int:
    log = ULog(str(path), ["sensor_combined", "vehicle_status"])
    topics = {t.name: t.data for t in log.data_list if t.multi_id == 0}
    s, status = topics.get("sensor_combined"), topics.get("vehicle_status")
    if s is None or status is None:
        return 0
    armed = status["arming_state"] == 2
    start = int(status["timestamp"][armed.argmax()])
    t = s["timestamp"].astype(np.int64) - start
    columns = {"flight": pa.array([path.stem] * len(t)).dictionary_encode(), "micros": t}
    columns |= {f"{short}{axis}": s[f"{name}[{i}]"].astype(np.float32) for short, name in (("a", "accelerometer_m_s2"), ("g", "gyro_rad"))
                for i, axis in enumerate("xyz")}
    pq.write_table(pa.table(columns), OUT / f"{path.stem}.parquet")
    return len(t)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(6) as pool:
        counts = list(pool.map(convert, sorted((HERE / "raw").glob("*.ulg")), chunksize=4))
    print(f"{sum(counts):,} readings of 6 values from {sum(c > 0 for c in counts)} flights, {sum(f.stat().st_size for f in OUT.iterdir()) / 1e6:.0f} MB")

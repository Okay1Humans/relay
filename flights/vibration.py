"""Spark over every motion-sensor reading: how hard each drone shook, and where its recording has holes.

    python sensors.py && python vibration.py

For each second of each flight it takes the spread of the acceleration, then joins that
with the flight events to compare time in the air with time on the ground. numpy repeats
the calculation for a sample of flights, and the two must agree.
"""
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F

HERE = Path(__file__).resolve().parent
HOLE = 100_000  # microseconds without a reading


def main() -> None:
    spark = (SparkSession.builder.master("local[8]").appName("relay-vibration").config("spark.ui.enabled", "false")
             .config("spark.driver.bindAddress", "127.0.0.1").config("spark.driver.host", "127.0.0.1").config("spark.driver.memory", "4g")
             .config("spark.sql.shuffle.partitions", "32").getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")
    began = time.perf_counter()
    readings = spark.read.parquet(str(HERE / "work" / "sensors")).where("micros >= 0")
    readings = readings.withColumns({"second": F.floor(F.col("micros") / 1e6).cast("int"),
                                     "force": F.sqrt(F.expr("double(ax)*ax + double(ay)*ay + double(az)*az")),
                                     "gap": F.col("micros") - F.lag("micros").over(Window.partitionBy("flight").orderBy("micros"))})
    seconds = readings.groupBy("flight", "second").agg(F.count("*").alias("readings"), F.stddev_pop("force").alias("shake"),
                                                       F.count(F.when(F.col("gap") > HOLE, 1)).alias("holes")).cache()
    events = spark.read.schema("flight string, kind string, t double, height double").json(str(HERE / "events.jsonl.gz"))
    height = events.where("kind = 'sample' AND height IS NOT NULL").select("flight", F.floor("t").cast("int").alias("second"), "height")
    placed = seconds.join(F.broadcast(height), ["flight", "second"])
    flights = {r["flight"]: r.asDict() for r in seconds.groupBy("flight").agg(
        F.sum("readings").alias("readings"), F.percentile_approx("shake", 0.5, 100_000).alias("shake"), F.sum("holes").alias("holes")).collect()}
    where = {r["air"]: r.asDict() for r in placed.groupBy((F.col("height") > 0.5).alias("air")).agg(
        F.count("*").alias("seconds"), F.expr("percentile_approx(shake, 0.5, 100000)").alias("shake")).collect()}
    took = time.perf_counter() - began
    total = sum(f["readings"] for f in flights.values())

    checked = random.Random(3).sample(sorted(flights), 25)
    for name in checked:
        table = pq.read_table(HERE / "work" / "sensors" / f"{name}.parquet", columns=["micros", "ax", "ay", "az"]).to_pydict()
        t = np.array(table["micros"])
        keep = t >= 0
        force = np.sqrt(sum(np.array(table[a], dtype=float)[keep] ** 2 for a in ("ax", "ay", "az")))
        t = t[keep]
        order = np.argsort(t, kind="stable")
        t, force = t[order], force[order]
        shakes = sorted(np.std(part) for part in np.split(force, np.flatnonzero(np.diff(t // 1_000_000)) + 1))
        assert len(t) == flights[name]["readings"] and int((np.diff(t) > HOLE).sum()) == flights[name]["holes"], name
        assert abs(shakes[(len(shakes) + 1) // 2 - 1] - flights[name]["shake"]) < 1e-6, name
    spark.stop()
    report = {"flights": len(flights), "readings": total, "values": total * 6, "seconds": round(took, 1), "readings_per_second": round(total / took),
              "shake_in_air": round(where[True]["shake"], 2), "shake_on_ground": round(where[False]["shake"], 2), "seconds_in_air": where[True]["seconds"],
              "flights_with_holes": sum(f["holes"] > 0 for f in flights.values()), "holes": sum(f["holes"] for f in flights.values()),
              "flights_checked_with_numpy": len(checked)}
    (HERE / "results" / "vibration.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    sys.exit(main())

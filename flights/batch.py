"""Spark check of the streamed numbers.

    python stream.py && python batch.py

The stream updates each flight's summary as events arrive. This job starts again from
the raw event file, calculates the same summaries another way, and compares every
field of every flight. If the two disagree, one of them is wrong.
"""
import json
import sys
from pathlib import Path

from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F

HERE = Path(__file__).resolve().parent
SCHEMA = ("flight string, kind string, n int, t double, length double, mode string, armed boolean, height double, "
          "battery double, text string")
FIELDS = ["length", "events", "max_height", "lowest_battery", "modes", "losses_air", "losses_ground", "losses_off", "failsafes"]


def summaries(spark, path: str):
    events = spark.read.schema(SCHEMA).json(path).dropDuplicates(["flight", "n"])
    # Carry the latest known motor state and height forward to every later event.
    earlier = Window.partitionBy("flight").orderBy("n").rowsBetween(Window.unboundedPreceding, -1)
    known = events.withColumns({
        "motors": F.coalesce(F.last(F.when(F.col("kind") == "state", F.col("armed")), ignorenulls=True).over(earlier), F.lit(True)),
        "above": F.last("height", ignorenulls=True).over(earlier),
        "loss": (F.col("kind") == "note") & F.lower("text").contains("control lost")})
    place = (F.when(~F.col("loss"), None).when(~F.col("motors"), "off").when(F.col("above") < 0.3, "ground").otherwise("air"))
    known = known.withColumn("place", place)
    count = lambda name: F.count(F.when(F.col("place") == name, 1)).cast("int")
    return known.groupBy("flight").agg(
        F.max("length").alias("length"), F.count("*").cast("int").alias("events"), F.max("height").alias("max_height"),
        F.min("battery").alias("lowest_battery"),
        F.sort_array(F.collect_set(F.when((F.col("kind") == "state") & F.col("armed"), F.col("mode")))).alias("modes"),
        count("air").alias("losses_air"), count("ground").alias("losses_ground"), count("off").alias("losses_off"),
        F.transform(F.array_sort(F.collect_list(F.when(F.lower("text").startswith("failsafe"), F.struct("n", "text")))),
                    lambda item: item["text"]).alias("failsafes"))


def differences(batch: dict, stream: dict) -> list[str]:
    found = [f"{flight}: only in one of them" for flight in sorted(batch.keys() ^ stream.keys())]
    for flight in sorted(batch.keys() & stream.keys()):
        for field in FIELDS:
            if batch[flight][field] != stream[flight][field]:
                found.append(f"{flight}.{field}: batch {batch[flight][field]}, stream {stream[flight][field]}")
    return found


def main() -> None:
    # Bind to this machine only; the web page Spark normally opens is not needed.
    spark = (SparkSession.builder.master("local[4]").appName("relay-flights").config("spark.ui.enabled", "false")
             .config("spark.driver.bindAddress", "127.0.0.1").config("spark.driver.host", "127.0.0.1")
             .config("spark.sql.shuffle.partitions", "8").getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")
    batch = {r["flight"]: r.asDict() for r in summaries(spark, str(HERE / "events.jsonl.gz")).collect()}
    spark.stop()
    stream = {r["flight"]: r for r in json.loads((HERE / "work" / "stream_summaries.json").read_text())}
    found = differences(batch, stream)
    # A comparison that cannot fail proves nothing: change one number and it has to notice.
    first = next(iter(stream))
    assert len(differences(batch, stream | {first: stream[first] | {"events": -1}})) == len(found) + 1
    report = {"flights": len(batch), "values_compared": len(batch) * len(FIELDS), "differences": len(found)}
    (HERE / "results" / "batch.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1), *found[:20], sep="\n")
    sys.exit(bool(found))


if __name__ == "__main__":
    main()

"""Measure running stage-4 revisions on a quarter set against the starting policy's start_loss.
usage: measure4.py SET.json URL [URL2]   (two URLs: quarters split over two services)
Per quarter: world_4 World over HTTP, world.audit, held.quarter_score(loss, start_loss); a broken
rule, a late answer or a misreport scores 0 (as held.score). Prints a JSON line per quarter, then
the mean, the worst and what the worst share."""
import json
import os
import sys
import threading
import time

SIM = os.environ.get("SIM_DIR", "/Users/Shared/dark-factory/workspace/starfield-buildathon-2026/"
                                "challenges/exposure/test")
sys.path.insert(0, SIM)
import held  # noqa: E402
import world_4 as world  # noqa: E402


def one(row, url):
    q = world.make_quarter(row["seed"], profile=row["profile"], **row["sizes"])
    svc = world.Http(url)
    out = {k: row[k] for k in ("kind", "seed", "start_loss")}
    t0 = time.time()
    try:
        w = world.World(q, svc, 4)
        w.play()
        world.audit(w)
        out["loss"] = w.result.loss
        out["score"] = held.quarter_score(out["loss"], row["start_loss"])
        out["vs_start"] = round(out["loss"] / row["start_loss"], 3)
    except Exception as e:  # noqa: BLE001
        out.update(loss=None, score=0.0, broke=("%s: %s" % (type(e).__name__, e))[:300])
    out["slowest_s"] = round(svc.slowest, 3)
    out["secs"] = round(time.time() - t0, 1)
    svc.close()
    return out


def main(path, urls):
    with open(path, encoding="utf-8") as fh:
        rows = json.load(fh)["quarters"]
    results = [None] * len(rows)
    lock = threading.Lock()

    def worker(k, url):
        for i in range(k, len(rows), len(urls)):
            results[i] = one(rows[i], url)
            with lock:
                print(json.dumps(results[i]), flush=True)

    ths = [threading.Thread(target=worker, args=(k, u)) for k, u in enumerate(urls)]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    scores = [r["score"] for r in results]
    worst = min(results, key=lambda r: r["score"])
    by_kind = {}
    for r in results:
        by_kind.setdefault(r["kind"], []).append(r["score"])
    print(json.dumps({"mean": round(sum(scores) / len(scores), 1), "worst": worst["score"],
                      "worst_quarter": worst, "not_better_than_start": sum(s <= 0 for s in scores),
                      "worse_than_start": [r["seed"] for r in results if r.get("loss") is None or
                                           r["loss"] > r["start_loss"]],
                      "by_kind": {k: round(sum(v) / len(v), 1) for k, v in sorted(by_kind.items())}}))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])

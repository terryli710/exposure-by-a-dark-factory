"""Play one stage-3 simulator quarter against URL and audit it.
  play3.py URL SEED PROFILE SIZE   SIZE: largest | default | days=N,deployments=N,...  -> one JSON line"""
import json, os, sys, time
SIM = os.environ.get("SIM_DIR", "/Users/Shared/dark-factory/workspace/starfield-buildathon-2026/challenges/exposure/test")
sys.path.insert(0, SIM)
import world_3 as world  # noqa: E402


def sizes(size, profile):
    if size == "largest":
        return world.largest(profile)
    if size == "default":
        return {}
    return {k: int(v) for k, v in (kv.split("=") for kv in size.split(","))}


def main(url, seed, profile, size):
    t0 = time.time()
    q = world.make_quarter(seed, profile=profile, **sizes(size, profile))
    svc = world.Http(url)
    w = world.World(q, svc, 3)
    out = {"seed": seed, "profile": profile, "size": size}
    try:
        out["loss"] = w.play().loss
        world.audit(w)
        out["audit"] = "ok"
    except Exception as e:  # noqa: BLE001
        out["broke"] = ("%s: %s" % (type(e).__name__, e))[:400]
    out["slowest_s"] = round(svc.slowest, 3)
    out["secs"] = round(time.time() - t0, 1)
    print(json.dumps(out), flush=True)


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4])

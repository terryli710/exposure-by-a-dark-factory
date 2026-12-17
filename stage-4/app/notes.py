"""GET /dashboard/notes (operations token): what the operations screen shows beside the
fixed parts, read from the state as it stands now (DESIGN.md, stage-4 fix notes 2 and 3).

- `amended`: {advisory_id: amended_day} for every advisory that was amended;
- `withdrawn`: how many advisories were withdrawn;
- `closing`: {"<deployment_id>/<advisory_id>": version} for every open exposure: the
  oldest released, unyanked version newer than the one run that the advisory's
  current ranges do not hold (what a team would move to), or null when none is
  released yet. It says nothing of requirements: the plan decides whether the move
  is allowed (rule 3).
"""
from bisect import bisect_right

from .timeline import contains


def dashboard_notes(st):
    amended, withdrawn = {}, 0
    for adv_id, adv in st.advisories.items():
        if adv.amended_day is not None:
            amended[adv_id] = adv.amended_day
        if adv.withdrawn_day is not None:
            withdrawn += 1
    closing, memo = {}, {}     # memo: deployments running the same version share it
    for dep_id in st.dep_order:
        dep = st.deployments[dep_id]
        for pkg, advs in st.open[dep_id].items():
            cur = dep.packages.get(pkg)
            if cur is None:
                continue
            rel = st.releases.get(pkg, ())
            yanked = st.yanked.get(pkg, ())
            texts = st.release_text.get(pkg, {})
            first = bisect_right(rel, cur)
            for adv_id in advs:
                key = (pkg, cur, adv_id)
                if key not in memo:
                    adv = st.advisories[adv_id]
                    found = None
                    for k in range(first, len(rel)):
                        v = rel[k]
                        if v not in yanked and not contains(adv.ranges, v):
                            found = texts[v]
                            break
                    memo[key] = found
                closing[dep_id + "/" + adv_id] = memo[key]
    return {"amended": amended, "withdrawn": withdrawn, "closing": closing}

#!/usr/bin/env python3
"""Read-only known-answer check of the eight reports against the development data set (CRM-RPT-001).

The expected answers are worked out here, in a different way from the reports (plain Python over the loader's own data),
and compared with what the running application returns to a signed-in staff account. Nothing is written: no export is
run (an export writes its audit record), and the account only reads.

  verify_dev_reports.py --base http://<host>:8180 --user priya.raman --password-file FILE

Expects the data set of scripts/seed_dev_dataset.py as loaded on the day in --today (default: the day it records)."""

import argparse
import base64
import datetime
import json
import os
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import seed_dev_dataset as seed  # noqa: E402

RESULTS = []


def check(label, ok, detail=""):
    RESULTS.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + label + ("" if ok else f"  {detail}"))


class Api:
    def __init__(self, base, user, password):
        self.base = base.rstrip("/")
        self.auth = base64.b64encode(f"{user}:{password}".encode()).decode()

    def get(self, path, params=None):
        q = urllib.parse.urlencode(params or {}, doseq=True)
        req = urllib.request.Request(f"{self.base}/api/v1/{path}" + (f"?{q}" if q else ""),
                                     headers={"Espo-Authorization": self.auth, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read())

    def report(self, report, **params):
        return self.get("Reports/run", dict(params, report=report))


def week(day):
    d = datetime.date.fromisoformat(day)
    return (d - datetime.timedelta(days=d.weekday())).isoformat()


def activities(ds):
    """Every call, meeting, presentation, bag drop and task as (kind, owner, event day, booked day, status, firm, enquiry postcode)."""
    enq = {e["name"]: e for e in ds["enquiries"]}
    firm = {f["name"]: f for f in ds["firms"]}
    out = []
    for c in ds["calls"]:
        e = enq[c["enquiry"]]
        out.append(("Call", c["owner"], c["start"][:10], c["booked"][:10], c["status"], firm[e["firm"]], e["postcode"]))
    for m in ds["meetings"]:
        e = enq[m["enquiry"]]
        out.append(("Meeting", m["owner"], m["start"][:10], m["booked"][:10], m["status"], firm[e["firm"]], e["postcode"]))
    for m in ds["events"]:
        kind = {"Presentation": "Presentation", "Bag Drop": "Bag drop", "Meeting": "Meeting"}[m["type"]]
        out.append((kind, m["owner"], m["start"][:10], m["booked"][:10], m["status"], firm[m["firm"]], None))
    for t in ds["tasks"]:
        e = enq[t["enquiry"]]
        out.append(("Task", t["owner"], t["due"][:10], t["booked"][:10], t["status"], firm[e["firm"]], e["postcode"]))
    return out


def area(postcode):
    out = ""
    for ch in (postcode or "").strip().upper():
        if ch.isalpha():
            out += ch
        else:
            break
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--user", required=True)
    ap.add_argument("--password-file", required=True)
    ap.add_argument("--today", default=None)
    a = ap.parse_args()
    ds = seed.build(datetime.date.fromisoformat(a.today) if a.today else None)
    today = ds["today"]
    api = Api(a.base, a.user, open(a.password_file).read().strip())
    teams_of = {s["key"]: s["teams"] or [] for s in ds["staff"]}
    name_of = {s["key"]: f"{s['firstName']} {s['lastName']}" for s in ds["staff"]}
    acts = activities(ds)

    opts = api.get("Reports/options")
    check("options: eight reports, named people, teams, service types", len(opts["reports"]) == 8 and len(opts["teams"]) == 3 and len(opts["serviceTypes"]) == 10 and len(opts["users"]) >= 7, opts["reports"][:1])
    user_id = {u["name"]: u["id"] for u in opts["users"]}

    # ---- A03.1 weekly sales team activity
    lo, hi = "2026-10-05", "2026-11-29"
    kinds = ["call", "meeting", "presentation", "bagdrop", "othermeeting"]
    res = api.report("weekly-team-activity", **{"from": lo, "to": hi, "kinds[]": kinds})
    exp, distinct = {}, 0
    for kind, owner, day, _b, _s, _f, _p in acts:
        if kind == "Task" or not lo <= day <= hi:
            continue
        distinct += 1
        for t in (teams_of[owner] or ["(No team)"]):
            cell = exp.setdefault((week(day), t), {})
            cell[kind] = cell.get(kind, 0) + 1
    got = {(r["week"], r["team"]): r for r in res["rows"]}
    check("A03.1 one row per week and team", set(got) == set(exp), (sorted(set(got) ^ set(exp))[:5]))
    ok = all(got[k]["total"] == sum(v.values()) for k, v in exp.items() if k in got)
    check("A03.1 each row's total matches the underlying activities", ok)
    ok = all(got[k].get("k_" + {"Call": "call", "Meeting": "meeting", "Presentation": "presentation", "Bag drop": "bagdrop"}[kind], 0) == n
             for k, v in exp.items() if k in got for kind, n in v.items())
    check("A03.1 each kind's count matches", ok)
    check("A03.1 the overall total counts each activity once (a person in two teams is not double counted)", res["total"] == distinct,
          (res["total"], distinct, sum(r["total"] for r in res["rows"])))
    check("A03.1 team rows add up to more than the total (people in two teams)", sum(r["total"] for r in res["rows"]) > res["total"])
    sample = next(iter(got.values()))
    det = api.get("Reports/detail", {"report": "weekly-team-activity", "from": lo, "to": hi, "kinds[]": kinds, "groupBy": "none",
                                     "weekStart": sample["drill"]["weekStart"], "teamId": sample["drill"].get("teamId", "")})
    check("A03.1 drill-down lists exactly the activities behind the count", len(det["detail"]) == sample["total"], (len(det["detail"]), sample["total"]))

    # ---- A03.2 individual activity, boundaries and kinds
    who = "priya"
    mine = sorted({d for k, o, d, *_ in acts if o == who})
    d0 = mine[len(mine) // 2]
    day_after = (datetime.date.fromisoformat(d0) + datetime.timedelta(days=1)).isoformat()
    day_before = (datetime.date.fromisoformat(d0) - datetime.timedelta(days=1)).isoformat()
    on_d0 = sum(1 for k, o, d, *_ in acts if o == who and d == d0)
    allk = list(opts["kinds"])
    r = api.report("individual-activity", **{"from": d0, "to": d0, "userId": user_id[name_of[who]], "kinds[]": allk})
    check(f"A03.2 a one-day range includes that day ({d0}) and only it", r["total"] == on_d0, (r["total"], on_d0))
    r = api.report("individual-activity", **{"from": day_after, "to": day_after, "userId": user_id[name_of[who]], "kinds[]": allk})
    check("A03.2 the next day excludes it", r["total"] == sum(1 for k, o, d, *_ in acts if o == who and d == day_after))
    r = api.report("individual-activity", **{"from": day_before, "to": d0, "userId": user_id[name_of[who]], "kinds[]": allk})
    check("A03.2 both ends are included", r["total"] == sum(1 for k, o, d, *_ in acts if o == who and day_before <= d <= d0))
    r = api.report("individual-activity", **{"from": "2026-01-01", "to": "2027-12-31", "userId": user_id[name_of[who]], "kinds[]": allk})
    expk = {}
    for k, o, *_ in acts:
        if o == who:
            expk[k] = expk.get(k, 0) + 1
    check("A03.2 everything for one person, by kind, matches", {x["kind"]: x["total"] for x in r["rows"]} == expk, ({x["kind"]: x["total"] for x in r["rows"]}, expk))
    r = api.report("individual-activity", **{"from": "2026-01-01", "to": "2027-12-31", "kinds[]": allk})
    check("A03.2 asking for no person is refused in words", r.get("refused") == "user_required", r)

    # ---- A03.3 / A03.4 presentations and meetings booked
    lo, hi = "2026-10-20", "2026-11-12"
    r = api.report("presentations-booked", **{"from": lo, "to": hi})
    exp = [x for x in acts if x[0] == "Presentation" and lo <= x[3] <= hi]
    check("A03.3 presentations by booking date match", r["total"] == len(exp), (r["total"], len(exp)))
    r = api.report("presentations-booked", **{"from": lo, "to": hi, "basis": "event"})
    exp = [x for x in acts if x[0] == "Presentation" and lo <= x[2] <= hi]
    check("A03.3 the same range by event date matches", r["total"] == len(exp), (r["total"], len(exp)))
    # a range where "booked" and "takes place" give different answers, so the choice of meaning is visible
    for lo2, hi2 in (("2026-10-01", "2026-10-31"), ("2026-11-01", "2026-11-30"), ("2026-10-15", "2026-11-05"), ("2026-12-01", "2026-12-31")):
        by_booked = len([x for x in acts if x[0] == "Presentation" and lo2 <= x[3] <= hi2])
        by_event = len([x for x in acts if x[0] == "Presentation" and lo2 <= x[2] <= hi2])
        if by_booked != by_event:
            rb = api.report("presentations-booked", **{"from": lo2, "to": hi2})
            re_ = api.report("presentations-booked", **{"from": lo2, "to": hi2, "basis": "event"})
            check(f"A03.3 {lo2} to {hi2}: booked={by_booked} but takes place={by_event}, and the report shows both", (rb["total"], re_["total"]) == (by_booked, by_event), (rb["total"], re_["total"]))
            break
    else:
        check("A03.3 the data has a range where booked and event dates differ", False)
    r = api.report("presentations-booked", **{"from": "2026-01-01", "to": "2027-12-31"})
    check("A03.3 a presentation is not counted as a meeting or bag drop", r["total"] == len([x for x in acts if x[0] == "Presentation"]))
    r = api.report("meetings-booked", **{"from": "2026-01-01", "to": "2027-12-31"})
    check("A03.4 meetings exclude presentations and bag drops", r["total"] == len([x for x in acts if x[0] == "Meeting"]), (r["total"],))
    lo, hi = "2026-11-01", "2026-11-30"
    r = api.report("meetings-booked", **{"from": lo, "to": hi})
    check("A03.4 meetings booked in a month match", r["total"] == len([x for x in acts if x[0] == "Meeting" and lo <= x[3] <= hi]))
    edge = next(x[3] for x in acts if x[0] == "Meeting")
    r1 = api.report("meetings-booked", **{"from": edge, "to": edge})
    check("A03.4 a one-day booking range includes that day", r1["total"] == len([x for x in acts if x[0] == "Meeting" and x[3] == edge]) >= 1)

    # ---- A03.5 enquiries by firm, group, postcode
    full = {"from": "2026-01-01", "to": "2027-12-31"}
    firm = {f["name"]: f for f in ds["firms"]}
    r = api.report("enquiries-by-firm-group", **full)
    expg = {}
    for e in ds["enquiries"]:
        g = firm[e["firm"]]["group"] or "No group"
        expg[g] = expg.get(g, 0) + 1
    check("A03.5 enquiries by group (independent firms under 'No group') match", {x["label"]: x["count"] for x in r["rows"]} == expg, ({x["label"]: x["count"] for x in r["rows"]}, expg))
    check("A03.5 every enquiry is counted once", r["total"] == len(ds["enquiries"]) == sum(x["count"] for x in r["rows"]))
    r = api.report("enquiries-by-firm-group", **dict(full, groupBy="headOffice"))
    heads = {}
    for e in ds["enquiries"]:
        f = firm[e["firm"]]
        heads[f["parent"] or f["name"]] = heads.get(f["parent"] or f["name"], 0) + 1
    check("A03.5 branches roll up into their head office", {x["label"]: x["count"] for x in r["rows"]} == heads)
    r = api.report("enquiries-by-firm-group", **dict(full, postcode="NG", groupBy="firm"))
    expng = [e for e in ds["enquiries"] if area(firm[e["firm"]]["postcode"]) == "NG"]
    check("A03.5 firm postcode area NG", r["total"] == len(expng) and len(expng) > 0, (r["total"], len(expng)))
    r = api.report("enquiries-by-firm-group", **dict(full, postcode="N", groupBy="firm"))
    check("A03.5 a bare N does not pick up NG", r["total"] == len([e for e in ds["enquiries"] if area(firm[e["firm"]]["postcode"]) == "N"]) == 0)
    r = api.report("enquiries-by-firm-group", **dict(full, groupName="Calder", groupBy="firm"))
    check("A03.5 group name filter", r["total"] == len([e for e in ds["enquiries"] if (firm[e["firm"]]["group"] or "").startswith("Calder")]))
    r = api.report("enquiries-by-firm-group", **dict(full, groupName="No group", groupBy="firm"))
    check("A03.5 independent firms only", r["total"] == len([e for e in ds["enquiries"] if not firm[e["firm"]]["group"]]))

    # ---- A03.6 service type, firm, date, postcode prefixes
    r = api.report("enquiries-by-service-type", **dict(full, postcode="PE, NG", postcodeSource="enquiry"))
    exp = {}
    for e in ds["enquiries"]:
        if area(e["postcode"]) in ("PE", "NG"):
            exp[e["service"]] = exp.get(e["service"], 0) + 1
    check("A03.6 PE and NG enquiry postcodes by service type match", {x["label"]: x["count"] for x in r["rows"]} == exp and r["total"] == sum(exp.values()), ({x["label"]: x["count"] for x in r["rows"]}, exp))
    r = api.report("enquiries-by-service-type", **dict(full, postcode="PE1", postcodeSource="enquiry", groupBy="none"))
    pe1 = [e for e in ds["enquiries"] if e["postcode"].split(" ")[0] == "PE1"]
    check("A03.6 district PE1 does not pick up PE12 or PE2", r["total"] == len(pe1) and len(pe1) > 0, (r["total"], len(pe1)))
    lo, hi = "2026-09-01", "2026-11-15"
    r = api.report("enquiries-by-service-type", **{"from": lo, "to": hi, "groupBy": "month"})
    exp = {}
    for e in ds["enquiries"]:
        if lo <= e["booked"][:10] <= hi:
            exp[e["booked"][:7]] = exp.get(e["booked"][:7], 0) + 1
    check("A03.6 enquiries created in a date range, by month", {x["label"]: x["count"] for x in r["rows"]} == exp, ({x["label"]: x["count"] for x in r["rows"]}, exp))
    r = api.report("enquiries-by-service-type", **{"from": lo, "to": hi, "dateBasis": "close", "groupBy": "stage"})
    exp = {}
    for e in ds["enquiries"]:
        if lo <= e["close"] <= hi:
            exp[e["stage"]] = exp.get(e["stage"], 0) + 1
    check("A03.6 by close date, by stage", {x["label"]: x["count"] for x in r["rows"]} == exp)
    st = opts["serviceTypes"][0]
    r = api.report("enquiries-by-service-type", **dict(full, serviceTypeId=st["id"], groupBy="none"))
    check("A03.6 one service type", r["total"] == len([e for e in ds["enquiries"] if e["service"] == st["name"]]))

    # ---- A03.7 geography of meetings: what is recorded
    r = api.report("meeting-geography", **{"from": "2026-01-01", "to": "2027-12-31"})
    exp = {}
    for k, o, d, b, s, f, pc in acts:
        if k in ("Meeting", "Presentation", "Bag drop"):
            a2 = area(f["postcode"]) or "(none recorded)"
            exp[a2] = exp.get(a2, 0) + 1
    check("A03.7 meetings grouped by the postcode area of their firm", {x["area"]: x["total"] for x in r["rows"]} == exp, ({x["area"]: x["total"] for x in r["rows"]}, exp))

    # ---- A03.8 outstanding tasks by individual
    r = api.report("outstanding-tasks")
    exp = {}
    for k, o, d, b, s, f, pc in acts:
        if k == "Task" and s in ("Not Started", "Started"):
            e = exp.setdefault(name_of[o], {"total": 0, "overdue": 0})
            e["total"] += 1
            e["overdue"] += 1 if d < today else 0
    got = {x["person"]: {"total": x["total"], "overdue": x["overdue"]} for x in r["rows"]}
    check("A03.8 outstanding tasks and overdue counts by person match", got == exp, (got, exp))
    check("A03.8 completed tasks are left out", r["total"] == sum(v["total"] for v in exp.values()) and r["total"] < len([x for x in acts if x[0] == "Task"]))
    r = api.report("outstanding-tasks", includeDeferred="1")
    check("A03.8 including Deferred changes nothing when none is deferred", r["total"] == sum(v["total"] for v in exp.values()))

    # ---- refusals in words, not errors
    for label, params, want in (
            ("reversed range", {"from": "2026-12-02", "to": "2026-12-01"}, "range_reversed"),
            ("half a range", {"from": "2026-12-02"}, "range_incomplete"),
            ("impossible date", {"from": "2026-02-30", "to": "2026-03-01"}, "date_invalid"),
            ("bad postcode", {"from": "2026-12-01", "to": "2026-12-02", "postcode": "12 34"}, "postcode_invalid")):
        r = api.report("enquiries-by-service-type", **params)
        check(f"refused: {label}", r.get("refused") == want, r)
    r = api.report("no-such-report")
    check("refused: unknown report", r.get("refused") == "report_unknown", r)

    print(f"\n{sum(RESULTS)}/{len(RESULTS)} checks passed")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())

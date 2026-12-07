from collections import Counter

from modules.homeguard.hazard_assessment import UNSUPPORTED


def build_report(assessment):
    f = assessment["findings"]
    hazards = [x for x in f if x["status"] == "potential hazard"]
    actions = [x["action"] for x in hazards]
    if assessment["clutter"]:
        actions.append(f"{assessment['loose_count']} loose items detected: consider tidying this area.")
    return {
        "objects": dict(Counter(x["label"] for x in f)),
        "hazards": [{k: x[k] for k in ("label", "confidence", "reason")} for x in hazards],
        "uncertain": [x["label"] for x in f if x["status"] == "uncertain"],
        "clutter": assessment["clutter"],
        "actions": list(dict.fromkeys(actions)),
        "unsupported": UNSUPPORTED,
    }


def to_markdown(report, title):
    lines = [f"# {title}", "", f"Potential hazards: {len(report['hazards'])}"]
    lines += [f"- {h['label']} ({h['confidence']:.0%}): {h['reason']}" for h in report["hazards"]]
    lines += ["", "## Suggested actions"] + [f"- {a}" for a in report["actions"] or ["None from supported checks."]]
    lines += ["", f"Uncertain detections: {', '.join(report['uncertain']) or 'none'}",
              "", "## Not checked"] + [f"- {u}" for u in report["unsupported"]]
    lines += ["", "This is an aid, not a safety certification. It cannot guarantee accident prevention."]
    return "\n".join(lines)


def compare(before, after):
    """Compare two reports. Counts only: it cannot tell that two boxes are the same object."""
    b, a = Counter(h["label"] for h in before["hazards"]), Counter(h["label"] for h in after["hazards"])
    return {"before": sum(b.values()), "after": sum(a.values()),
            "no_longer_flagged": dict(b - a), "newly_flagged": dict(a - b)}

"""Rules applied on top of object detections. A rule match is a *potential* concern."""

# COCO classes that are commonly loose items when left on a floor
LOOSE = {"backpack", "handbag", "suitcase", "bottle", "cup", "bowl", "book", "sports ball",
         "umbrella", "skateboard", "frisbee", "baseball bat", "tennis racket", "scissors",
         "knife", "remote", "cell phone", "laptop", "teddy bear", "vase"}
BULKY = {"chair", "potted plant", "bicycle", "bench", "suitcase", "dog", "cat"}
CLUTTER_COUNT = 5

UNSUPPORTED = ["Loose wires and cables", "Liquid spills", "Steps, rugs and uneven floors",
               "Doorways found automatically"]


def overlap(box, zone):
    """Share of the object's base (bottom 25%) that lies inside the zone."""
    x1, y1, x2, y2 = box
    y1 = y2 - (y2 - y1) * 0.25
    ix = max(0, min(x2, zone[2]) - max(x1, zone[0]))
    iy = max(0, min(y2, zone[3]) - max(y1, zone[1]))
    area = (x2 - x1) * (y2 - y1)
    return ix * iy / area if area > 0 else 0.0


SURFACES = {"dining table", "bed", "couch"}


def on_furniture(box, detections):
    """True if the object's base sits on a table, bed or couch box, well above that box's bottom."""
    cx, bottom = (box[0] + box[2]) / 2, box[3]
    return any(d["label"] in SURFACES and d["box"][0] <= cx <= d["box"][2]
               and d["box"][1] <= bottom <= d["box"][3] - 0.2 * (d["box"][3] - d["box"][1]) for d in detections)


def assess(detections, path_zone=None, door_zone=None, sure=0.5):
    """Classify each detection as potential hazard, uncertain, or just an object."""
    findings = []
    loose = 0
    for d in detections:
        label = d["label"]
        relevant = label in LOOSE or label in BULKY
        reasons = []
        if relevant:
            if path_zone and overlap(d["box"], path_zone) >= 0.3:
                reasons.append("in the walking path you marked")
            if door_zone and overlap(d["box"], door_zone) >= 0.3:
                reasons.append("in the doorway area you marked")
        raised = label in LOOSE - BULKY and on_furniture(d["box"], detections)
        if relevant and (d["confidence"] < sure or (reasons and raised)):
            status = "uncertain"
        elif reasons:
            status = "potential hazard"
        else:
            status = "detected object"
        if raised:
            reasons, status = [], "uncertain" if status != "detected object" else status
        loose += label in LOOSE and d["confidence"] >= sure
        action = (f"Check the {label} and move it clear of the {'doorway' if reasons and 'doorway' in reasons[-1] else 'path'}."
                  if reasons else "")
        findings.append({**d, "status": status, "reason": " and ".join(reasons), "action": action})
    return {"findings": findings, "clutter": loose >= CLUTTER_COUNT, "loose_count": int(loose)}

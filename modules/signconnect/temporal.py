"""Clean up tracked landmark sequences before features: (frames, 2 slots, 21 points, xyz).

A slot is all zeros when no hand was tracked. Nothing is ever extrapolated: positions are only
filled between two real detections that are close in time and place.
"""
import numpy as np

MAX_GAP = 3          # longest run of missing frames that is filled
MAX_STEP = 1.5       # palm lengths per frame; a bigger jump across a gap is not trusted
MOVED = 1.0          # palm lengths away from the resting place that count as signing
PAD = 2              # frames kept either side of the movement
MIN_TRACKED = 0.4    # share of frames that must show a real hand (sparsest training clip: 0.42)


def palm(hand):
    return float(np.linalg.norm(hand[9] - hand[0])) or 1.0


def continuity(seq):
    """Keep a lone hand in the slot it was just in, even if it crosses the middle of the picture."""
    seq = seq.copy()
    last, age = [None, None], [99, 99]
    for t in range(len(seq)):
        present = seq[t].any(axis=(1, 2))
        if present.sum() == 1:
            h = int(present.argmax())
            wrist = seq[t, h, 0, :2]
            d = [np.linalg.norm(wrist - last[s]) if last[s] is not None and age[s] <= MAX_GAP + 1 else np.inf
                 for s in (0, 1)]
            best = int(np.argmin(d))
            if best != h and d[best] < 2.0 * palm(seq[t, h]) and d[best] < .5 * d[h]:
                seq[t, best] = seq[t, h]
                seq[t, h] = 0
        for s in (0, 1):
            if seq[t, s].any():
                last[s], age[s] = seq[t, s, 0, :2].copy(), 0
            else:
                age[s] += 1
    return seq


def fill_gaps(seq):
    """Linear interpolation across short, plausible gaps only."""
    out = seq.copy()
    for h in (0, 1):
        seen = np.flatnonzero(seq[:, h].any(axis=(1, 2)))
        for a, b in zip(seen[:-1], seen[1:]):
            n = b - a - 1
            if 0 < n <= MAX_GAP and \
                    np.linalg.norm(seq[b, h, 0, :2] - seq[a, h, 0, :2]) <= MAX_STEP * (n + 1) * palm(seq[a, h]):
                for k in range(1, n + 1):
                    out[a + k, h] = seq[a, h] + (seq[b, h] - seq[a, h]) * k / (n + 1)
    return out


def smooth(seq):
    """Light 1-2-1 smoothing, only where the hand is present on both neighbouring frames."""
    out = seq.copy()
    present = seq.any(axis=(2, 3))
    for t in range(1, len(seq) - 1):
        for h in (0, 1):
            if present[t - 1:t + 2, h].all():
                out[t, h] = .25 * seq[t - 1, h] + .5 * seq[t, h] + .25 * seq[t + 1, h]
    return out


def active_span(seq):
    """First and last frame of the signing: where a wrist is away from where it rested.

    This makes resting time before and after the sign (and so the recording length) matter
    little. Falls back to first..last visible hand when no clear movement is found.
    """
    present = seq.any(axis=(2, 3))
    visible = np.flatnonzero(present.any(axis=1))
    first_seen, last_seen = int(visible[0]), int(visible[-1])
    starts, ends = [], []
    for h in (0, 1):
        i = np.flatnonzero(present[:, h])
        if len(i) < 4:
            continue
        size = np.median([palm(seq[k, h]) for k in i])
        wrist = seq[i, h, 0, :2]
        left_start = i[np.linalg.norm(wrist - np.median(wrist[:3], axis=0), axis=1) > MOVED * size]
        before_end = i[np.linalg.norm(wrist - np.median(wrist[-3:], axis=0), axis=1) > MOVED * size]
        if len(left_start):
            starts.append(int(left_start[0]))
        if len(before_end):
            ends.append(int(before_end[-1]))
    if starts and ends:
        lo, hi = max(first_seen, min(starts) - PAD), min(last_seen, max(ends) + PAD)
        if hi - lo >= 5:
            return lo, hi
    return first_seen, last_seen


def tracked_share(seq):
    """Share of frames with a real hand between the first and last detection."""
    any_hand = seq.any(axis=(1, 2, 3))
    visible = np.flatnonzero(any_hand)
    return float(any_hand[visible[0]:visible[-1] + 1].mean()) if len(visible) else 0.0


def prepare(seq):
    """Return the cleaned sequence and its active span."""
    cleaned = smooth(fill_gaps(continuity(seq)))
    return cleaned, active_span(cleaned)

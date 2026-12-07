"""MediaPipe hand landmarks: 2 hands x 21 points x (x, y, z)."""
import threading

import numpy as np

from config import settings


TRACKER_API = 2        # bump when HandTracker gains or changes methods: a running app then builds a fresh one
TRAIN_ASPECT = 16 / 9  # shape of the INCLUDE videos
RESCUE_BELOW = 0.6     # if hands are found in fewer frames than this, try a second, tolerant pass
RESCUE_CONF = 0.3


def aspect_factor(rgb):
    """x is a fraction of image width, so rescale it to what a 16:9 frame would give."""
    return rgb.shape[1] / rgb.shape[0] / TRAIN_ASPECT


class HandTracker:
    def __init__(self):
        if not settings.HAND_MODEL.exists():
            raise FileNotFoundError(f"Hand model missing: {settings.HAND_MODEL}")
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision
        self._mp = mp
        self._det = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(settings.HAND_MODEL)), num_hands=2))

    _lock = threading.Lock()  # the live preview and a recording analysis can share one detector

    def _detect(self, image):
        with self._lock:
            return self._det.detect(image)

    def landmarks(self, rgb):
        """Return array (2,21,3): slot 0 = hand on image left, slot 1 = right; zeros if absent."""
        res = self._detect(self._mp.Image(image_format=self._mp.ImageFormat.SRGB,
                                          data=np.ascontiguousarray(rgb)))
        out = np.zeros((2, 21, 3), np.float32)
        hands = [np.array([[p.x, p.y, p.z] for p in h], np.float32) for h in res.hand_landmarks]
        hands.sort(key=lambda h: h[0, 0])
        if len(hands) == 1:
            out[int(hands[0][0, 0] > 0.5)] = hands[0]
        elif hands:
            out[:] = hands[:2]
        out[..., [0, 2]] *= aspect_factor(rgb)
        return out

    def track(self, frames):
        """Landmarks for a whole recording.

        Blur and noise mostly make the detector lose hands. If the normal per-frame pass finds them
        in too few frames, a second pass tracks them from frame to frame with lower detector
        confidence, and is used only if it finds hands in more frames. The classifier's own
        confidence threshold and mismatch check are not affected.
        """
        marks = [self.landmarks(f) for f in frames]
        share = lambda m: sum(x.any() for x in m) / max(1, len(m))
        self.rescued = False
        if share(marks) < RESCUE_BELOW:
            second = _VideoPass(self._mp)
            again = [second.landmarks(f) for f in frames]
            second.close()
            if share(again) > share(marks):
                self.rescued = True
                return again
        return marks

    def close(self):
        self._det.close()


class _VideoPass(HandTracker):
    def __init__(self, mp):
        from mediapipe.tasks.python import BaseOptions, vision
        self._mp, self._time = mp, 0
        self._det = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(settings.HAND_MODEL)), num_hands=2,
            running_mode=vision.RunningMode.VIDEO, min_hand_detection_confidence=RESCUE_CONF,
            min_hand_presence_confidence=RESCUE_CONF, min_tracking_confidence=RESCUE_CONF))

    def _detect(self, image):
        self._time += 80
        return self._det.detect_for_video(image, self._time)


def draw(rgb, lm):
    import cv2
    img = np.ascontiguousarray(rgb).copy()
    h, w = img.shape[:2]
    bones = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8), (5, 9), (9, 10), (10, 11),
             (11, 12), (9, 13), (13, 14), (14, 15), (15, 16), (13, 17), (0, 17), (17, 18), (18, 19), (19, 20)]
    for hand in lm:
        if not hand.any():
            continue
        pts = [(int(x / aspect_factor(rgb) * w), int(y * h)) for x, y, _ in hand]
        for a, b in bones:
            cv2.line(img, pts[a], pts[b], (205, 146, 112), 2)
        for p in pts:
            cv2.circle(img, p, 3, (230, 203, 186), -1)
    return img

# Blur, missing landmarks and timing (new model)

## Why soft footage failed
The hand detector loses hands; the positions it does find stay close. Share of hand detections recovered,
compared with the sharp clip (64 clips): mild blur 44%, motion blur 29%, low resolution 53%, dim and noisy 26%,
heavy blur 2%. A second tracking pass with lower detector confidence recovered 62 / 49 / 73 / 52%.

## What changed
- Gaps of up to 3 frames are filled between two real detections that are close together; never extrapolated.
- Light smoothing; a lone hand stays in the slot it was just in.
- Signing is cut out by movement, so resting time and recording length matter much less.
- Added wrist velocity, speed and hand-to-hand movement; movement values count double.
- Under 40% of frames with a real hand: no prediction.
- Under 60%: a second, tolerant tracking pass, used only if it finds more.
- Confidence threshold 0.6 unchanged. Mismatch limit uses the same rule; its value is 83.0 in the new
  feature space (original: 68.1 as first trained, 67.7 after the Teach-signs retraining).

## Measured (held-out recording group, 190 clips): correct top guess / accepted correct / accepted wrong
| Test (simulated) | Original features | New features |
|---|---|---|
| As recorded | 122 / 40 / 1 | 132 / 62 / 2 |
| Short tracking gaps | 100 / 19 / 0 | 111 / 47 / 3 |
| Landmark jitter | 74 / 8 / 0 | 123 / 34 / 0 |
| Extra rest after | 56 / 11 / 8 | 132 / 63 / 1 |
| Extra rest before | 50 / 2 / 0 | 134 / 64 / 1 |
| Half frame rate | 119 / 33 / 1 | 118 / 39 / 2 |
| Uneven speed | 73 / 15 / 0 | 130 / 66 / 1 |

In the "gaps" test, 11 of 190 clips fell under the 40% tracking floor and got no prediction.

## Blur (64 clips), correct top guess, original → new features, then with the second pass (under 60%)
mild blur 21 → 31 → 32; motion blur 19 → 19 → 26; low resolution 26 → 26 → 32; dim/noisy 19 → 11 → 22;
heavy blur 0 → 0. Heavy blur remains unusable. Dim footage is worse than before without the second pass.

## Limits
All degradations are simulated on dataset videos. No real webcam recording was tested.
Settings were chosen while looking at these clips, so expect less on new people.
One dataset sample, "Good night", became Unknown when the second pass ran at a 75% trigger; the trigger is 60%.

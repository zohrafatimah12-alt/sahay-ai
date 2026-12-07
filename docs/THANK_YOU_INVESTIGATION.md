# "Thank you" rejected at 34% confidence (investigation, nothing changed)

Reported recording: both hands, left-hand option off, 29/32 frames, wrist travel 7.2,
confidence 34%, mismatch 57.7 (limit 68.1). Its landmarks were not available, and the
top guess behind the 34% is not known.

## Checked and found consistent
- Training and live input use the same `landmarks()` and `sequence_features()`; re-extracting
  the 190 clips reproduced all 190 saved training samples. 2112 features.
- Hand slots are ordered by image position; the webcam frames are captured unmirrored
  (only the preview is mirrored), as in training.
- All 21 "Thank you" clips are two-handed (both hands to the mouth, then forward/down).
  Median wrist travel 6.7, so 7.2 is normal.

## Evidence
1. **Sensitivity to timing.** Features cover first to last frame with a visible hand, including
   resting hands. Repeating rest frames on held-out "Thank you" clips:

   | Input | Top guess correct | Accepted at 0.6 | Median top-class confidence |
   |---|---|---|---|
   | As recorded (about 2.4 s) | 12/21 | 12/21 | 0.74 |
   | +0.7 s rest after | 15/21 | 8/21 | 0.48 |
   | +1.4 s rest after | 8/21 | 0/21 | 0.28 |
   | +0.7 s rest before | 7/21 | 4/21 | 0.38 |

   The webcam records about 3.8 s. The padding is simulated (frozen frames).
2. **Weak on unseen recording groups.** Holding out one of six groups (by clothing/background)
   at a time: 12/21 correct. Two groups scored 0/4 and 0/3, with confidence 0.34-0.54 and
   wrong guesses (Alright, How are you, Hello, Pleased). INCLUDE here has no signer IDs, and
   the same people may appear in other signs' training clips.

## Conclusion
Both are real weaknesses and either could give 34%. **Which one caused this recording is not
proven.** The "Download diagnostics" file of that recording would show the top guess.

## Trial change applied: shorter webcam capture
The recorder was shortened to 2.5 s as a trial, then set to 3.5 s (32 frames, clock based) once the movement-based features made resting time harmless: 2.5 s cut off longer signs such as "How are you" (3.2 s).
Model, threshold, feature extraction and preprocessing are unchanged.
Measured with a fake camera in headless Edge, timer throttling off, four recordings each:
old 3455-3563 ms, new 2507-2520 ms, always 32 frames.

**Not shown:** that "Thank you" is now recognised. No real held-out recording has been made.
A late or slow signer can now be cut off, and resting time still affects the features.

## If more data is needed
- At least 8 consenting signers, each recording every supported sign 10 times, on a webcam,
  head to waist, with natural variation in start delay.
- Split by whole signer (for example 5 train, 1 validation, 2 test); a test signer never
  appears in training for any sign.
- Store a signer code with each sample first (the app does not do this yet).
- Report per-sign results and the accepted rate on the test signers only.

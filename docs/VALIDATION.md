# Validation results

## Dataset
INCLUDE Greetings (CC BY 4.0): 2 zips, 2.78 GB, MD5 checksums match Zenodo. 190 clips, 9 signs, 21-22 each, none skipped.
Signs: Alright, Good Morning, Good afternoon, Good evening, Good night, Hello, How are you, Pleased, Thank you.

## Accuracy (signer overlap between train and test is likely; new-person accuracy is unmeasured)
- 80/20 held-out split (152 train, 38 test): 78.9% raw (30/38).
- 5-fold cross-validation: 77.4% raw; 37.4% accepted at threshold 0.6, of which 98.6% correct.
- Per sign (held-out): Alright 2/4, Good Morning 3/4, Good afternoon 4/5, Good evening 3/4, Good night 3/4, Hello 5/5, How are you 3/4, Pleased 4/4, Thank you 3/4.

| Threshold | Accepted of 38 | Correct |
|---|---|---|
| 0.30 | 35 | 31 |
| 0.45 | 24 | 22 |
| 0.60 (default) | 15 | 14 |

- Unseen-sign rejection (one sign left out of training, threshold 0.6): 80.5% reported Unknown; "Thank you" only 10/21.
- The deployed model is trained on all 190 clips. Reproduce: `python -m utils.train_include`, then `python -m utils.holdout`.

## Browser checks (headless Edge, camera FAKED with a dataset clip; not a real webcam)
- "How are you": recognised in 2 of 4 recordings (64%, 69%); the other two were Unknown (34%, 52%).
- "Hello": 1 recording, Unknown (27%).
- These clips were in training, so a real signer should expect worse.

## First real webcam attempt
Result: hands in 32/32 frames, Unknown ("unlike any training example"), 26%. The recording was not saved, so the cause is inferred.
- The screenshot shows one raised hand on the image's right, framed head and shoulders.
- 175 of 190 training samples show both hands; signers start and end with hands at rest.
- Experiments on the 9 reference clips: removing the rest at start and end made 9/9 Unknown (28-33%); removing the resting hand 6/9; mirroring 7/9; a frozen pose 9/9 (29-34%).
- Feature size (2112) and order are identical for training and webcam (same function). Frame shape is corrected to 16:9.
- Underlying weakness: the model partly relies on how the dataset was filmed. A proper fix is to trim rest and ignore the idle hand in both training and inference, then re-evaluate.

## Not verified
Real webcam with a real signer; audible speech (headless browser had no voices); phone or tablet hardware; offline with the network disconnected.

## Input methods (headless Edge; fake camera; clips were in training, so not an accuracy test)
- Video upload: MOV, MP4 and WebM versions of the "Alright" clip were recognised (97-98%).
- Photo: preview, hand detection and the no-hand message work. No sign is predicted from a photo.
- Video link: one public direct .webm (Wikimedia, Nigerian Sign Language "Hello", CC BY-SA 4.0) was retrieved and analysed; result Unknown (39%). One link is not proof of reliability.
- YouTube, Instagram, TikTok and Facebook are not supported: recognised and refused without any request.
- Webcam: start/stop, single initialisation and error messages work with a fake camera. Real camera not verified.

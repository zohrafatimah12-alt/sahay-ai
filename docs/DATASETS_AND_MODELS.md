# Datasets and models
| Item | Source | Licence |
|---|---|---|
| INCLUDE ISL dataset, Greetings category | AI4Bharat, https://zenodo.org/records/4010759 | CC BY 4.0 (attribution required) |
| Hand Landmarker | Google MediaPipe | Apache 2.0 |
| YOLOv8n (COCO, 80 classes) | Ultralytics | AGPL-3.0 (matters if you distribute or host the app) |

Vocabulary and per-sign sample counts are listed in SignConnect → Vocabulary; training writes `models/metrics.json`.
One dataset clip per sign is copied to `assets/videos/` for video replies.

HomeGuard uses these COCO classes: see `LOOSE` and `BULKY` in `modules/homeguard/hazard_assessment.py`.
COCO has no class for cables, spills, rugs, steps or doorways. Supporting them needs a licensed, annotated dataset and custom YOLO or segmentation training (not done).

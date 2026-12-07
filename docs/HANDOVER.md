# Handover (December 2026)

## Audit: blockers found and what was done
| Finding | Action |
|---|---|
| `server.address = localhost` would break cloud hosting | Removed; pass it on the local command |
| Unpinned requirements; GPU PyTorch by default | Pinned, CPU wheels, `packages.txt` added |
| Model and sample videos were git-ignored | `.gitignore` rewritten |
| One shared database for all visitors if deployed | `SAHAY_PUBLIC=1`: temporary database per browser session |
| "Video stays on this computer" would be false online | Wording changed |
| Visitors could retrain the shared model | Switched off in public mode |
| Direct links showed an unstyled page | Fixed earlier (`pages/` renamed to `views/`) |
| Original model contains a tenth label, "thank u" (retrained from Teach signs) | Left untouched, not uploaded; new model has nine |

No API keys or secrets are used.

## Works (tested locally)
- All 8 pages at laptop (1280 px) and phone (390 px) widths in headless Edge
- Sample clip and uploaded clip recognised (both are training data: shows function, not accuracy)
- Direct video link retrieval; clear refusal for YouTube, Instagram, TikTok, Facebook
- HomeGuard photo analysis and report saving; simulated alert and acknowledgement
- Caregiver request and acknowledgement (automated page test)

## Not done or not verified
- No deployment: no live URL yet
- Webcam recognition with a real person; webcam on the cloud or on a phone
- A fresh install from `requirements.txt`
- Audible speech
- Testing with Deaf signers or ISL experts; real signer IDs

## Run locally
```bash
cd ~/sahay-ai && . .venv/bin/activate && streamlit run app.py --server.address localhost
```
Push and deploy: [DEPLOY.md](DEPLOY.md). Demo script: [DEMO.md](DEMO.md). Model: [MODEL_REPORT.md](MODEL_REPORT.md),
[ROBUSTNESS.md](ROBUSTNESS.md), [TRAINING.md](TRAINING.md).

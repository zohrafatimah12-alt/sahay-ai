# Hosted deployment: owner-only sign learning, private storage, visitor contacts

## Who can do what
| | Visitors | Owner (signed in) |
|---|---|---|
| SignConnect recognition, Text to Sign, Quick Communication, Model Performance | yes | yes |
| HomeGuard, floor-plan editor, alerts, SOS, caregiver, reports, demo page | yes | yes |
| Emergency contacts (their own) | yes | yes |
| Teach signs, upload teaching recordings, train, promote, delete learned signs | **no** | yes |

Owner-only is enforced twice: the Teach tab shows only a sign-in box to visitors, and every function that writes models or recordings
refuses anyone who is not signed in (`services/access.py`, `require_owner`). Removing the screen is not what protects the data.

## How the owner signs in
1. On your own computer: `python -m utils.owner_hash`. Pick a long passphrase (12+ characters, used nowhere else).
   It prints one line, `SAHAY_OWNER_HASH = "scrypt$..."`. The passphrase is not saved anywhere.
2. Put that line in the host's Secrets. Only the salted hash is stored; it cannot be turned back into the passphrase.
3. On the site: SignConnect > Teach Signs > type the passphrase. The sign-in lasts two hours or until you press Sign out.
4. Guessing is slowed: one second per wrong try, and five wrong tries (counted across all visitors) pause sign-in for five minutes.
   If no hash is set, nobody can sign in and learning stays locked.

## Private storage (persistent)
Taught-sign models, candidates and teaching recordings are kept in a **private** store, not in the public code repository.
- At start-up the app downloads them. After you teach, train, promote or delete, the app uploads the change.
- If the download failed, uploads are refused, so a failed start can never wipe the store.
- If an upload fails you see a red message in the sidebar; the change is then only on the server and may be lost on restart.
- Secrets: `SAHAY_STORE = "hf:YOUR-USER/sahay-private"` and `HF_TOKEN = "..."` (a fine-grained token that can write to that one
  repository only). Both live in the host's Secrets, never in the code.
- The store is a Hugging Face *dataset* repository set to **Private**. It keeps a history, so any change can be rolled back.
- Visitors cannot download these files: the app has no file list or download for them, and the token is only on the server.
- What is stored: see `docs/PRIVATE_STORE_FILES.txt`.

## Visitors' contacts
Each visitor's contacts are saved in **their own browser** (localStorage) and restored when they come back on the same browser.
- Another visitor cannot see or edit them: every browser session also gets its own temporary server database, and the stored copy is
  in a different person's browser.
- The server keeps no permanent contact data and has no accounts. During a visit the contacts sit in that session's temporary
  database on the host; it is cleared when the host restarts.
- Clearing browser data, a private window, or another device means the contacts are not there. Demo contacts are never stored.
- Contacts are never mixed with sign-learning data and are never uploaded to the private store.

## Run settings (host Secrets)
```
SAHAY_PUBLIC = "1"
SAHAY_OWNER_HASH = "scrypt$..."
SAHAY_STORE = "hf:YOUR-USER/sahay-private"
HF_TOKEN = "hf_..."
```
Not tested on a real host yet: the Hugging Face upload/download, the build, memory, the camera and notifications online.


## Streamlit Community Cloud specifics
- **Main file:** `app.py` (repository root). `requirements.txt` and `packages.txt` are read from the root; `requirements-dev.txt` is not used.
- **Python:** choose it in Advanced settings when you create the app. It **cannot be changed later** without deleting and redeploying,
  and `runtime.txt` is ignored. `requirements.txt` has CPU-only torch wheels for 3.12, 3.13 and 3.14; **3.13 is the version tested**.
- **Secrets** (App settings > Secrets, TOML; top-level string values are also exposed as environment variables, and the app reads both):
```toml
SAHAY_PUBLIC = "1"
SAHAY_OWNER_HASH = "scrypt$...$..."      # from: python -m utils.owner_hash
SAHAY_STORE = "hf:YOUR-USER/sahay-private"
HF_TOKEN = "hf_..."                       # fine-grained: write access to that one dataset repo only
```
- Before the event run `python -m utils.store_check` (with the same two values in your environment) to prove the token can read and write.
- The app never prints secrets; error messages show only the error type.
- The repository folder is assumed writable (it is where the owner's downloaded files and new teaching land). If it is not, the sidebar
  shows a red message and sign learning does not save, but recognition of already-loaded signs still works.

import io
import json
from pathlib import Path

import numpy as np
import streamlit as st
import streamlit.components.v1 as components
from PIL import Image

from components.recorder import recorder
from components.ui import header
from config import settings
from modules.signconnect import gesture_classifier as gc
from modules.signconnect import guidance, phrases, static, teach as taught  # the name `teach` is the tab below
from modules.signconnect.camera import decode_data_urls, live_preview, video_frames
from modules.signconnect.dataset import diagnostics, features_for
from modules.signconnect.export import landmark_export
from modules.signconnect.hand_tracking import TRACKER_API, HandTracker, draw
from modules.signconnect.inputs import (PHOTO_TYPES, VIDEO_TYPES, InputError, read_photo,
                                        read_video, retrieve_link)
from modules.signconnect.social import ACCESS, credits, parse
from modules.signconnect.quality import frame_quality, recording_zip, warnings_for
from modules.signconnect.speech import copy_button, speak_button
from services import access, private_store
from services import database as db

header("SignConnect", "Demonstration recognition of a small set of isolated Indian Sign Language signs. Not a translator.")
state = st.session_state
state.setdefault("message", [])
state.setdefault("recent", [])


@st.cache_resource
def _tracker(api):
    return HandTracker()


def tracker():
    # keyed by the tracker interface version: a server that was already running when HandTracker
    # changed must not keep serving the old cached object (that raised AttributeError ... 'track')
    return _tracker(TRACKER_API)


def process(frames, result_for=None):
    raw = frames  # as captured, before any mirroring
    if state.get("left_hand"):
        frames = [f[:, ::-1].copy() for f in frames]
    marks = tracker().track(frames)
    seen = [i for i, m in enumerate(marks) if m.any()]
    if seen:
        mid = seen[len(seen) // 2]
        st.image(draw(frames[mid], marks[mid]), caption=f"Hands found in {len(seen)} of {len(frames)} frames", width=420)
    info = diagnostics(marks)
    rows = frame_quality(frames, marks)
    info["warnings"] = warnings_for(rows) + info["warnings"]
    info["frame_size"] = f"{frames[0].shape[1]}x{frames[0].shape[0]}"
    info["seconds"] = state.get("rec_seconds")
    info["mirrored"] = bool(state.get("left_hand"))
    info["second_tracking_pass_used"] = tracker().rescued
    info["advice"] = guidance.movement_advice(marks)
    info["instruction"] = guidance.one_instruction(info, rows, info["advice"])
    info["camera"] = state.get("camera_info")
    if result_for is not None:
        info["model"] = gc.which(result_for)
    features = features_for(result_for, marks)
    if result_for is not None and features is not None:
        z = result_for["scaler"].transform(features[None])
        p = result_for["svm"].predict_proba(z)[0]
        info["mismatch_score"] = round(float(result_for["nn"].kneighbors(z, n_neighbors=1)[0][0, 0]), 1)
        info["mismatch_limit"] = round(result_for["limit"], 1)
        if info["mismatch_score"] <= info["mismatch_limit"]:
            info["top_guesses"] = {str(result_for["labels"][i]): round(float(p[i]), 2) for i in p.argsort()[::-1][:3]}
        else:  # far from all training data the SVM returns the same numbers for any input
            info["top_guesses"] = "not meaningful: recording is outside the training range"
        info["mismatch_per_value"] = gc.mismatch_breakdown(result_for, features)["per_value"]
        info["feature_count"] = f"{features.size} (model expects {result_for['scaler'].n_features_in_})"
    shots = [0, len(frames) // 4, len(frames) // 2, 3 * len(frames) // 4, len(frames) - 1]
    clip = [Image.fromarray(draw(f, m)).resize((320, 320 * f.shape[0] // f.shape[1])) for f, m in zip(frames, marks)]
    gif = io.BytesIO()  # kept in memory only, so you can see what was actually captured
    clip[0].save(gif, "GIF", save_all=True, append_images=clip[1:], loop=0,
                 duration=int(1000 * (state.get("rec_seconds") or 3) / len(clip)))
    state.last_marks = marks  # kept so Teach can save exactly what the recogniser saw
    state.diag = (info, [draw(frames[i], marks[i]) for i in shots], gif.getvalue(), rows, raw)
    return features


WEBCAM, VIDEO, PHOTO = "Webcam", "Video link", "Photo"


def official_player(key, link):
    """Viewing only. No frames are read from the player, so there is never a result here."""
    info = parse(link)
    if not info:
        return
    platform = info["platform"]
    with st.expander(f"Watch it in the official {platform} player (not analysed)"):
        st.caption(ACCESS[platform])
        if st.button(f"Show the official {platform} player (contacts {platform})", key=f"embed_{key}"):
            state[f"embedded_{key}"] = info["url"]
        if state.get(f"embedded_{key}") != info["url"]:
            return
        try:
            who = credits(info)
        except ValueError as e:
            st.error(str(e))
            return
        st.success("Status: Embedded (viewing only, not analysed)")
        if who:
            st.text(f"Creator: {who['author']}\nTitle: {who['title']}\nPlatform: {platform}")
        else:
            st.text(f"Platform: {platform}. The creator is shown inside the player.")
        st.link_button(f"Open original on {platform}", info["url"])
        components.iframe(info["embed"], height=info["height"], width=info["width"])
        st.caption("A blank player or an error means the video is private, restricted or blocks embedding.")


def clear_link(key):
    state[f"url_{key}"] = ""
    state.pop(f"failed_{key}", None)


def video_input(key):
    """One link box. Retrieval and analysis follow automatically; upload is the fallback."""
    with st.form(f"linkform_{key}", border=False):
        link = st.text_input("Paste a video link", key=f"url_{key}", placeholder="https://example.org/sign.mp4")
        submitted = st.form_submit_button("Analyse video")
    st.caption("One sign per clip. The linked website is contacted from this computer; "
               "only use videos you have the right to use.")
    new_link = None
    if submitted and link.strip():
        state.pop("result", None)  # an older result must not look like it belongs to this link
        state.pop(f"failed_{key}", None)
        old = state.get(f"up_{key}")
        state[f"stale_{key}"] = old.file_id if old else None  # an earlier upload must not replace the link's result
        box = st.status("Identifying the link…")
        try:
            frames, size = retrieve_link(link, lambda message: box.update(label=message))
        except InputError as e:
            box.update(label="Video not retrieved", state="error")
            state[f"failed_{key}"] = (link.strip(), str(e))
        else:
            box.update(label=f"Video retrieved ({size / 1e6:.1f} MB), {len(frames)} frames read", state="complete")
            state[f"link_{key}"] = state.get(f"link_{key}", 0) + 1
            new_link = f"link-{state[f'link_{key}']}", lambda: frames
    failed = state.get(f"failed_{key}")
    if failed:
        st.error(f"Status: Not analysed. {failed[1]}")
        st.button("Try another link", key=f"again_{key}", on_click=clear_link, args=(key,))
        official_player(key, failed[0])
    with st.expander("Upload the video file instead", expanded=bool(failed)):
        up = st.file_uploader("Video file (MP4, MOV or WebM)", list(VIDEO_TYPES), key=f"up_{key}")
    if new_link:
        return new_link
    if not up or up.file_id == state.get(f"stale_{key}"):
        return None, None
    state.pop(f"failed_{key}", None)
    try:
        frames = read_video(up.getvalue(), Path(up.name).suffix)
    except InputError as e:
        st.error(str(e))
        return None, None
    return up.file_id, lambda: frames


def live_camera(key):
    """Camera panel. While it is on, a still every half second is checked by the recognition pipeline's own hand
    detector and drawn back over the video, and recording only starts once the needed hands are steady.

    It is a fragment, so these checks do not rerun the page (or interrupt an analysis that is running)."""
    need = 2 if state.get(f"both_{key}", True) else 1
    st.toggle("Both hands are needed for this sign", value=True, key=f"both_{key}",
              help="Switch off for a sign made with one hand.")

    @st.fragment
    def panel():
        feedback = state.get(f"live_{key}")
        value = recorder(key=f"rec_{key}", default=None, feedback=feedback, need=need)
        if not value:
            return
        if value.get("kind") == "clip":
            if (state.get(f"clip_{key}") or {}).get("id") != value["id"]:
                state[f"clip_{key}"] = value
                st.rerun()  # the page, not just this panel, has to analyse the new recording
        elif value.get("kind") == "preview" and (feedback or {}).get("seq") != value["seq"]:
            frame = decode_data_urls([value["frame"]])[0]
            state[f"live_{key}"] = {"seq": value["seq"], **live_preview(frame, tracker(), bool(state.get("left_hand")), need)}
            st.rerun(scope="fragment")

    panel()


def get_input(key, photo=False):
    """Return (id, frame reader) for a new webcam recording, video file or video link."""
    mode = st.radio("Input", [WEBCAM, VIDEO] + ([PHOTO] if photo else []), horizontal=True, key=f"mode_{key}")
    state.rec_seconds = None
    if mode == WEBCAM:
        live_camera(key)
        value = state.get(f"clip_{key}")
        if not value:
            return None, None
        state.rec_seconds = round(value["ms"] / 1000, 1) if "ms" in value else None
        state.camera_info = value.get("camera")
        return value["id"], lambda: decode_data_urls(value["frames"])
    if mode == PHOTO:
        photo_panel(key)
        return None, None
    return video_input(key)


def photo_panel(key):
    st.warning("A photo has no movement. The nine trained greeting signs all involve movement, so they cannot be "
               "recognised from a photo. Only still poses you taught under Teach signs > Still pose (photo) can be "
               "recognised here, by a separate model.")
    up = st.file_uploader("Upload a photo (JPG, PNG or WEBP)", list(PHOTO_TYPES), key=f"photo_{key}")
    if not up:
        return
    if state.get("photo_id") != up.file_id:  # an earlier result must not appear to describe this photo
        state.photo_id = up.file_id
        state.pop("result", None)
    try:
        image = read_photo(up)
    except InputError as e:
        st.error(str(e))
        return
    st.image(image, caption="Preview", width=420)
    if st.button("Analyse photo", key=f"check_{key}"):
        frame = np.array(image)
        marks = tracker().landmarks(frame)
        count = int(marks.any(axis=(1, 2)).sum())
        if not count:
            st.error("No hand was detected in this photo. Unknown / Not recognized.")
            return
        st.image(draw(frame, marks), caption=f"{count} hand(s) detected", width=420)
        model = static.load()
        if model is None:
            st.info("Hand landmarks found, but no still-pose model has been taught and promoted yet, so no sign is "
                    "predicted. Teach poses under Teach signs > Still pose (photo).")
            return
        r = static.recognise(model, marks)
        if r["label"] == gc.UNKNOWN:
            st.warning(f"Unknown / Not recognized: {r['reason']}.")
        else:
            st.success(f"Recognised still pose: {r['label']}")
            st.write(r["meaning"] and f"Meaning, as entered when it was taught: {r['meaning']}"
                     or "No description was entered when this pose was taught.")
        if r["reason"] != "unlike any training example":
            st.progress(r["confidence"], text=f"Classifier confidence {r['confidence']:.0%} (a model score, not a guarantee)")
        st.caption("Still-photo model, promoted candidate: " + (static.promoted() or ("unknown",))[0])



def board_panel(key):
    """Ten large phrase buttons. Choosing one shows it big, with speech, copy and a full-screen view for another person."""
    with st.container(key=f"board_{key}"):
        cols = st.columns(2)
        for i, phrase in enumerate(phrases.QUICK):
            if cols[i % 2].button(phrase, key=f"q_{key}_{i}", use_container_width=True):
                state.board_phrase = phrase
    chosen = state.get("board_phrase")
    if chosen:
        st.html(f'<div class="result-big ok" aria-live="polite">{chosen}</div>')
        a, b = st.columns(2)
        with a:
            speak_button(chosen, db.get_setting("speech_rate", 0.95))
        with b:
            copy_button(chosen)
        if st.button("Show full-screen to another person", key=f"show_{key}", use_container_width=True):
            show_other(chosen)


@st.dialog("Message", width="large")
def show_other(text):
    st.html(f'<div class="show-other" role="alert">{text}</div>')
    speak_button(text, db.get_setting("speech_rate", 0.95))


def result_card(r):
    """What an ordinary user sees: the phrase large, a status, and Speak / Copy / Retry. Technical detail stays in the expanders."""
    if r["label"] != gc.UNKNOWN:
        level = "High" if r["confidence"] >= 0.85 else "Good"
        st.html(f'<div class="result-big ok" aria-live="polite">{r["label"]}</div>'
                f'<div class="result-sub">Recognised · {level} confidence ({r["confidence"]:.0%}). '
                f'A model score, not a guarantee.</div>'
                '<div class="result-sub">What this means: the recording looked most like this sign among the ones the model knows. '
                'It is a suggestion to check, not a translation.</div>')
        a, b = st.columns(2)
        with a:
            speak_button(r["label"], db.get_setting("speech_rate", 0.95))
        with b:
            copy_button(r["label"])
        if st.button("Try again", key="retry_ok", use_container_width=True):
            state.pop("result", None)
            state.pop("diag", None)
            st.rerun()
        return
    info = state.diag[0] if state.get("diag") else {}
    st.html('<div class="result-big bad" role="alert">Unknown / Try again</div>')
    st.info(info.get("instruction") or "Try once more, slightly slower, and make the whole sign.")
    if st.button("Try again", key="retry_bad", type="primary"):
        state.pop("result", None)
        state.pop("diag", None)
        st.rerun()
    with st.expander("Or send a quick message instead"):
        board_panel("fallback")

STAGES = ["Ready", "Recording", "Analyzing", "Recognized", "Unknown / Try again"]


def strip_html(active):
    """Where the flow is now. Recording happens inside the camera panel, which shows its own live status."""
    cls = {"Recognized": " good", "Unknown / Try again": " bad"}.get(active, "")
    return '<ol class="rs" aria-label="Recognition status">' + "".join(
        f'<li class="{"on" + cls if s == active else ""}"{" aria-current=step" if s == active else ""}>{s}{" (shown in the camera panel)" if s == "Recording" else ""}</li>'
        for s in STAGES) + "</ol>"


def stage_of(r):
    return "Ready" if not r else ("Unknown / Try again" if r["label"] == gc.UNKNOWN else "Recognized")


NEW, ORIGINAL = "New (nine signs)", "Original"
with st.expander("Advanced: recognition model"):
    choice = st.radio("Recognition model", [NEW, ORIGINAL], horizontal=True, key="model_choice",
                      help="The original model is kept unchanged so the two can be compared.")
    st.caption("Supported isolated signs: " + ", ".join(settings.SIGNS) + ". Nothing else is recognised, "
               "and there is no sentence translation.")
recognise, reply, board, teach, vocab = st.tabs(["Sign Recognition", "Text to Sign", "Quick Communication", "Teach Signs", "Model Performance"])
model = gc.load("original" if choice == ORIGINAL else None)

with recognise:
    if model is None:
        st.warning("No trained model yet. Run `python -m utils.train_include` or record samples under Teach signs.")
    else:
        st.html('<div class="steps"><div><b>1</b>Sit back so your head and waist are in view. Rest both hands low.</div>'
                '<div><b>2</b>Press Start camera. Record unlocks when the preview sees your hands.</div>'
                '<div><b>3</b>Press Record, then sign after "SIGN NOW" and lower your hands.</div></div>')
        labels = sorted(str(x) for x in model["labels"])
        st.html('<div class="card"><h4>What this prototype recognises</h4><p>' + ", ".join(labels) + f'.</p>'
                f'<p>{len(labels)} isolated signs, taken from the model that is active now. It is a limited-vocabulary prototype, '
                'not full ISL translation: it cannot read sentences, finger-spelling or signs outside this list, '
                'and it answers “Unknown / Try again” when a recording does not match any of them well enough.</p></div>')
        samples = {p.stem: p for p in sorted(settings.VIDEOS.glob("*")) if p.suffix.lower() in (".mp4", ".mov")}
        with st.expander("No camera? Try a sample video"):
            pick = st.selectbox("Sample clip", list(samples), key="sample_pick") if samples else None
            use_sample = st.button("Analyse this sample", disabled=not samples)
            st.caption("Dataset clips (INCLUDE, AI4Bharat, CC BY 4.0). The model was trained on clips including these, "
                       "so this shows how the app works, not how accurate it is.")
        st.toggle("I sign with my left hand (mirror the video)", key="left_hand")
        strip = st.empty()
        strip.html(strip_html(stage_of(state.get("result"))))
        ident, read = get_input("use", photo=True)
        if use_sample:
            state.sample_runs = state.get("sample_runs", 0) + 1
            state.rec_seconds = None
            ident, read = f"sample-{state.sample_runs}", lambda: video_frames(samples[pick])
        if ident and state.get("last_id") != ident:
            state.last_id = ident
            result = None
            strip.html(strip_html("Analyzing"))
            try:
                with st.spinner("Analysing hand movements…"):
                    feats = process(read(), model)
                    result = gc.predict(model, feats, db.get_setting("sign_threshold", 0.6))
            except Exception as e:  # show it plainly; never leave a result for frames that were not processed
                st.error(f"Status: Not analysed. The video was read but analysis failed ({type(e).__name__}: {e}).")
            state.result = result
            if result:
                accept = result["label"] != gc.UNKNOWN
                if db.get_setting("confirm_twice", False):
                    state.recent, accept = gc.smooth(state.recent, result["label"])
                    if accept:
                        state.recent = []
                if accept:
                    state.message.append(result["label"])
                    if db.get_setting("save_history", False):
                        db.insert("communications", direction="sign", message=result["label"],
                                  confidence=result["confidence"])
        r = state.get("result")
        strip.html(strip_html(stage_of(r)))
        if r:
            result_card(r)
            with st.expander("Details for this result"):
                st.caption("Status: Analysed")
                if r["label"] == gc.UNKNOWN:
                    st.write(f"Why: {r['reason']}. Nothing was added to the message.")
                if r["reason"] != "unlike any training example":  # the score means nothing there
                    st.progress(r["confidence"], text=f"Classifier confidence {r['confidence']:.0%} (a model score, not a guarantee)")
        if state.get("diag"):
            info, shots, gif, rows, raw = state.diag
            with st.expander("Diagnostics for the last recording"):
                for w in info["warnings"] if r else []:  # only beside the result they describe
                    st.warning(w)
                st.image(gif, caption="What was captured")
                st.image(shots, width=190, caption=["start", "25%", "middle", "75%", "end"])
                st.caption("Mismatch score: how unlike the training examples this recording is (not camera distance). "
                           "Above the limit means Unknown.")
                st.json(info)
                st.write("Per frame (hand positions are in the picture the model saw)")
                st.dataframe(rows, hide_index=True)
                st.download_button("Download diagnostics (numbers only)", json.dumps(info, indent=2), "sign-diagnostics.json")
                if st.checkbox("Let me download the captured frames (they show your face)"):
                    st.download_button("Download frames (.zip)", recording_zip(raw, rows), "sign-recording.zip")
                    st.caption("A file is saved only if you press this button. Share it only if you are comfortable.")
        with st.expander("Advanced: landmark export (optional)"):
            if not state.get("diag"):
                st.caption("No capture is in memory, so there is nothing to export.")
            else:
                info, _, _, rows, raw = state.diag
                st.warning("Hand landmarks are personal data, even without images. Export only if you choose to.")
                if st.checkbox("Prepare a numbers-only export of the latest capture"):
                    st.download_button("Download landmarks (.json)",
                                       landmark_export(raw, tracker(), info, rows, model, state.get("left_hand", False)),
                                       "sign-landmarks.json", "application/json")
                    st.caption("No images, video or names. A file is saved only if you press the button.")
        text = " ".join(state.message)
        st.subheader("Message")
        st.html(f'<div class="message" aria-live="polite">{text.replace("<", "&lt;") or "…"}</div>')
        if text:
            speak_button(text, db.get_setting("speech_rate", 0.95))
        if st.button("Clear message"):
            state.message, state.recent = [], []
            state.pop("result", None)
            state.pop("diag", None)
            st.rerun()

with reply:
    st.subheader("Type a phrase to see it signed")
    typed = st.text_input("Phrase", max_chars=200, placeholder="for example: Hello, how are you?", label_visibility="collapsed")
    known = sorted({v for v in phrases.ALIASES.values()})
    if typed.strip():
        st.html(f'<div class="message">{typed.replace("&", "&amp;").replace("<", "&lt;")}</div>')
        segments = phrases.plan(typed)
        shown = [(w, lab) for w, lab in segments if lab]
        missing = [w for w, lab in segments if not lab]
        for w, lab in shown:
            clip = phrases.clip_for(lab)
            if clip:
                st.markdown(f"**{lab}**")
                st.video(clip.read_bytes(), format="video/mp4")
        if shown:
            st.caption("Real clips from the INCLUDE dataset (AI4Bharat, CC BY 4.0): each shows one isolated sign, not a translated sentence.")
        if missing:
            st.warning("No verified ISL demonstration for: " + ", ".join(f'"{w}"' for w in missing) + ".")
        if not shown:
            st.info("Phrases that do have a verified demonstration: " + ", ".join(known) + ". For anything else, use Quick Communication.")
        if st.button("Save to history", disabled=not db.get_setting("save_history", False), help="Enable history in Settings."):
            db.insert("communications", direction="text", message=typed, confidence=None)
            st.toast("Saved locally")
    else:
        st.caption("Phrases with a verified demonstration: " + ", ".join(known) + ".")
        videos = {p.stem: p for p in sorted(settings.VIDEOS.glob("*")) if p.suffix.lower() in (".mov", ".mp4")}
        if videos:
            choice = st.selectbox("Or choose a sign to watch", list(videos))
            st.video(videos[choice].read_bytes(), format="video/mp4")
            st.caption("Clip from the INCLUDE dataset (AI4Bharat), CC BY 4.0.")

with board:
    st.subheader("Quick messages")
    st.caption("Choose a message. It appears large, can be spoken aloud, and can be shown full-screen to another person.")
    board_panel("main")

def save_pending():
    pend = state.pending
    try:
        taught.save_example(pend["signer"], pend["label"], pend["marks"])
        state.teach_note = ("success", f"Saved: {pend['label']} by signer {pend['signer']}.")
    except ValueError as e:
        state.teach_note = ("error", str(e))
    state.pending = None


def candidate_panel(kind):
    """kind: "moving" (video model) or "still" (photo model). Each has its own examples, candidates and promotion."""
    still = kind == "still"
    mine = static.counts() if still else taught.counts()
    found = static.candidates() if still else gc.candidates()
    total = sum(sum(v.values()) for v in mine.values())
    st.subheader("Train a candidate model")
    st.write(f"{total} saved examples from {len(mine)} signer(s). "
             + (f"Needs at least {static.MIN_SIGNS} poses with {static.MIN_PER_SIGN} photos each. " if still else
                "Training also uses the dataset clips. ")
             + "It is tested with each signer or group left out where possible, and saved as a **candidate**. "
               "The model the app uses is not changed.")
    if st.button("Train candidate" + ("" if still else " (a few minutes)"), disabled=total == 0, key=f"train_{kind}"):
        try:
            with st.status("Training...", expanded=True) as box:
                if still:
                    state[f"candidate_{kind}"] = static.build_candidate(box.write)
                else:
                    from utils import train_model
                    state[f"candidate_{kind}"] = train_model.build_candidate(box.write)
                box.update(label="Candidate saved", state="complete")
            found = static.candidates() if still else gc.candidates()
        except gc.NotEnoughData as e:  # refused before anything was built
            st.warning(f"Not enough data to train a candidate: {e} The model the app uses is unchanged.")
        except BaseException as e:  # a failed run leaves the model in use exactly as it was
            st.error(f"Training failed: {e}. The model the app uses is unchanged.")
    if not found:
        return
    ids = [i for i, _ in found]
    by_id = dict(found)
    pick = st.selectbox("Candidate to review", ids, key=f"pick_{kind}",
                        index=ids.index(state.get(f"candidate_{kind}")) if state.get(f"candidate_{kind}") in ids else 0,
                        format_func=lambda i: f"{i} ({by_id[i]['clips']} examples)")
    r = by_id[pick]
    ev = r["evaluation"]
    untrained = ev["untrained"]["left-out sign"]
    st.write(f"**Test result:** {ev.get('method', 'each group or signer left out in turn')}. Top guess correct "
             f"{ev['accuracy']:.0%} ({ev['clips']} tested), macro F1 {ev['macro_f1']:.2f}; accepted {ev['accepted']}, of which "
             f"correct {ev['accepted_correct']}; untrained signs wrongly accepted "
             + (f"{untrained[0]}/{untrained[1]}" if untrained else "not tested (needs three signs)")
             + f". Confidence threshold {r['threshold']}.")
    st.table([{"Sign": k, "Precision": f"{v['precision']:.2f}", "Recall": f"{v['recall']:.2f}", "F1": f"{v['f1']:.2f}",
               "Tested": v["clips"]} for k, v in ev["per_class"].items()])
    st.table([{"Held out": g, "Correct": c, "Tested": n} for g, (c, n) in ev["by_group"].items()])
    for note in ev.get("notes", []):
        st.caption("Note: " + note)
    if still:
        st.caption("Small photo sets give rough results. With one signer the test is optimistic.")
    else:
        st.caption("A signer with few clips gives a rough result. Dataset groups are judged by clothing and background, not ID.")
    sure = st.checkbox("I have read this report and want the app to use this candidate", key=f"sure_{kind}_{pick}")
    if st.button("Promote this candidate", disabled=not sure, key=f"promote_{kind}_{pick}"):
        try:
            (static.promote if still else gc.promote)(pick)
            st.success("Promoted. The previous model was kept under a dated name in models/. Try it in Recognise.")
            st.rerun()
        except Exception as e:
            st.error(f"Not promoted: {e}. The model the app uses is unchanged.")


def still_teach_panel():
    st.caption("A still pose is recognised from one photo, with no movement information, by its own model. "
               "Use signs that really are held still. Only landmark numbers are saved, never the photo.")
    a, b = st.columns(2)
    label = a.text_input("Name of the pose", max_chars=40, placeholder="for example: A")
    signer = b.text_input("Signer ID ", max_chars=20, placeholder="s01").strip()
    meaning = st.text_input("What it means (optional, shown with the result)", max_chars=300)
    ok = bool(label.strip()) and taught.valid_signer(signer)
    up = st.file_uploader("Upload a photo of the pose", list(PHOTO_TYPES), key="still_photo") if ok else None
    if not ok:
        st.info("Enter the pose name and a signer ID, then upload photos. Add at least 5 photos per pose, of different people if possible.")
    if up and state.get("still_id") != up.file_id:
        state.still_id = up.file_id
        state.pop("still_note", None)
        try:
            image = read_photo(up)
            marks = tracker().landmarks(np.array(image))
            state.still_pending = {"marks": marks, "label": label.strip(), "signer": signer, "meaning": meaning,
                                   "image": draw(np.array(image), marks) if marks.any() else None}
        except InputError as e:
            state.still_pending = None
            state.still_note = ("error", str(e))
    pend = state.get("still_pending")
    if pend and pend["image"] is None:
        st.error("No hand was found in this photo, so it cannot be saved.")
    elif pend:
        st.image(pend["image"], caption="Hands found", width=320)
        st.checkbox(f"I checked this photo and it shows the pose “{pend['label']}”", key="still_confirm")

        def save_still():
            try:
                static.save_example(pend["signer"], pend["label"], pend["marks"], pend["meaning"])
                state.still_note = ("success", f"Saved: {pend['label']} by signer {pend['signer']}.")
            except ValueError as e:
                state.still_note = ("error", str(e))
            state.still_pending = None

        c1, c2 = st.columns(2)
        c1.button("Save example", type="primary", disabled=not state.get("still_confirm"), on_click=save_still, key="save_still")
        c2.button("Discard", on_click=lambda: state.update(still_pending=None), key="discard_still")
    if state.get("still_note"):
        getattr(st, state.still_note[0])(state.still_note[1])
    mine = static.counts()
    if mine:
        poses = sorted({p for v in mine.values() for p in v})
        st.write("**Saved photos**")
        st.table([{"Signer": who, **{p: n.get(p, 0) for p in poses}, "Total": sum(n.values())} for who, n in mine.items()])
        who = st.selectbox("Delete all photos of a signer", list(mine), index=None, placeholder="Choose a signer ID", key="del_still")
        if st.button("Delete these photos", disabled=not who, key="del_still_btn"):
            static.delete_signer(who)
            st.rerun()
    candidate_panel("still")


def teach_panel():
    left, right = st.columns(2)
    label = left.selectbox("Sign you are recording", list(settings.SIGNS), index=None, placeholder="Choose one of the nine signs")
    signer = right.text_input("Signer ID", max_chars=20, placeholder="s01", help="A code for the person signing, not a name.").strip()
    if signer and not taught.valid_signer(signer):
        st.warning("Signer ID: letters, digits, - or _ only.")
    st.caption("Examples use the left-hand switch on the Sign Recognition tab. Only landmark numbers are saved, never video.")
    if not (label and taught.valid_signer(signer)):
        st.info("Choose a sign and enter a signer ID, then record or upload an example. Record several per sign.")
        ident, read = None, None
    else:
        ident, read = get_input("teach")
    if ident and state.get("teach_id") != ident:
        state.teach_id = ident
        state.pop("teach_note", None)
        feats = process(read())
        state.pending = {"marks": state.get("last_marks"), "label": label, "signer": signer, "ok": feats is not None}
    pend = state.get("pending")
    if pend and not pend["ok"]:
        st.error("Hands were not tracked well enough in this recording, so it cannot be saved. Try again with better light.")
    elif pend:
        st.success(f"Ready to save: **{pend['label']}** by signer **{pend['signer']}**.")
        st.checkbox(f"I watched this recording and it shows “{pend['label']}”", key="teach_confirm")
        a, b = st.columns(2)
        a.button("Save example", type="primary", disabled=not state.get("teach_confirm"), on_click=save_pending)
        b.button("Discard", on_click=lambda: state.update(pending=None))
    if state.get("teach_note"):
        getattr(st, state.teach_note[0])(state.teach_note[1])
    mine = taught.counts()
    if mine:
        st.write("**Saved examples**")
        st.table([{"Signer": who, **{s: n.get(s, 0) for s in settings.SIGNS}, "Total": sum(n.values())} for who, n in mine.items()])
        who = st.selectbox("Delete all examples of a signer", list(mine), index=None, placeholder="Choose a signer ID")
        if st.button("Delete these examples", disabled=not who):
            taught.delete_signer(who)
            st.rerun()
    candidate_panel("moving")


with teach:
    st.info("Learn each sign from a verified ISL source (for example the ISLRTC dictionary) or a fluent signer before recording.")
    if not access.panel():
        pass                                   # visitors: the sign-in box above; nothing below is shown or reachable
    else:
        what = st.radio("What are you teaching?", ["Moving sign (video or webcam)", "Still pose (photo)"], horizontal=True)
        (still_teach_panel if what.startswith("Still") else teach_panel)()

with vocab:
    if model is not None:
        st.write("**Signs this model knows:** " + ", ".join(map(str, model["labels"])))
    report = settings.ROOT / "models" / "report_v2.json"
    came_from = gc.promoted() if choice == NEW else None
    if came_from:
        ev = came_from[1]["evaluation"]
        st.write(f"The model in use is the promoted candidate {came_from[0]}. Tested with each group or signer left out: "
                 f"top guess correct {ev['accuracy']:.0%} of {ev['clips']} clips; accepted {ev['accepted_correct']} of "
                 f"{ev['accepted']} correctly.")
        st.table([{"Sign": k, "Precision": f"{v['precision']:.2f}", "Recall": f"{v['recall']:.2f}", "F1": f"{v['f1']:.2f}"}
                  for k, v in ev["per_class"].items()])
    elif choice == NEW and report.exists():
        r = json.loads(report.read_text())
        old, new = r["original"], r["new"]
        st.write("Tested by holding out one recording group at a time (dataset clips, not webcam):")
        st.table([{"": "Correct top guess", "Original method": f"{old['accuracy']:.0%}", "New model": f"{new['accuracy']:.0%}"},
                  {"": "Accepted, of which correct", "Original method": f"{old['accepted_correct']}/{old['accepted']}",
                   "New model": f"{new['accepted_correct']}/{new['accepted']}"},
                  {"": "Left-out sign wrongly accepted",
                   "Original method": f"{old['untrained']['left-out sign'][0]}/{old['untrained']['left-out sign'][1]}",
                   "New model": f"{new['untrained']['left-out sign'][0]}/{new['untrained']['left-out sign'][1]}"}])
        st.table([{"Sign": k, "Precision": f"{v['precision']:.2f}", "Recall": f"{v['recall']:.2f}",
                   "F1": f"{v['f1']:.2f}"} for k, v in new["per_class"].items()])
        st.caption("Optimistic: design choices were made on these same clips. Details in docs/MODEL_REPORT.md.")
    still_model = static.load()
    st.write("**Still-pose (photo) model:** " + (", ".join(map(str, still_model["labels"])) + f" (promoted candidate "
             f"{(static.promoted() or ('unknown',))[0]})" if still_model else "none taught and promoted yet"))
    st.caption("Dataset: INCLUDE (AI4Bharat), CC BY 4.0.")

# Owner changes (taught signs, recordings, candidates, promotion, deletions) are copied to the private store so they survive a restart.
if private_store.enabled() and access.is_owner():
    ok, note = private_store.push_if_changed("Owner update from the app")
    if note:
        (st.sidebar.caption if ok else st.sidebar.error)(note)

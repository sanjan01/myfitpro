"""
webcam.py — live camera capture for MyFitPro's photo/video inputs.

Two helpers, both returning (bytes, filename) or (None, None) so every page
can treat a live capture exactly like an uploaded file:

- photo_input(): a "Upload file" / "Use camera" switch. The camera path uses
  Streamlit's built-in st.camera_input — no extra dependencies.

- video_input(): a "Upload file" / "Record live" switch. The live path uses the
  third-party streamlit-webrtc package, which streams the browser camera to
  the server over WebRTC and records it to an .mp4 with aiortc's MediaRecorder.
  Only a public STUN server is configured (no TURN relay), so on very strict
  networks the connection can fail to start; the upload path always remains
  available as a fallback. If streamlit-webrtc isn't installed at all, the
  live option simply isn't offered — the rest of the app keeps working.
"""

import os
import uuid

import streamlit as st

try:
    from streamlit_webrtc import webrtc_streamer, WebRtcMode
    from aiortc.contrib.media import MediaRecorder
    LIVE_VIDEO_AVAILABLE = True
except Exception:  # package missing or failed to import on this host
    LIVE_VIDEO_AVAILABLE = False

RECORD_DIR = os.path.join("data", "webcam_records")
RTC_CONFIGURATION = {"iceServers": [{"urls": ["stun:stun.l.google.com:19302"]}]}


def photo_input(key, upload_label="Upload a photo", camera_label="Take a photo"):
    """Returns (image_bytes, filename) from either an upload or a live camera
    snapshot, or (None, None) if the user hasn't provided one yet. Previews the
    image itself (the camera widget shows its own snapshot), so callers don't."""
    source = st.radio(
        "Photo source", ["📁 Upload file", "📷 Use camera"],
        horizontal=True, key=f"{key}_photo_source", label_visibility="collapsed",
    )
    if source == "📷 Use camera":
        shot = st.camera_input(camera_label, key=f"{key}_camera")
        if shot is not None:
            return shot.getvalue(), f"camera_{key}.jpg"
        return None, None

    upl = st.file_uploader(upload_label, type=["jpg", "jpeg", "png"], key=f"{key}_photo_upload")
    if upl is not None:
        st.image(upl, use_container_width=True)
        return upl.getvalue(), upl.name
    return None, None


def _record_path_key(key):
    return f"_webcam_record_path_{key}"


def _reset_recording(key):
    path = st.session_state.pop(_record_path_key(key), None)
    if path and os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass  # stale file is harmless; a fresh path is used next time


def video_input(key, upload_label="Upload a video"):
    """Returns (video_bytes, filename) from either an upload or a live
    in-browser recording, or (None, None) if there isn't one yet. Previews the
    clip itself, so callers don't."""
    options = ["📁 Upload file"]
    if LIVE_VIDEO_AVAILABLE:
        options.append("🔴 Record live")
    source = st.radio(
        "Video source", options,
        horizontal=True, key=f"{key}_video_source", label_visibility="collapsed",
    )

    if source == "📁 Upload file":
        upl = st.file_uploader(upload_label, type=["mp4", "mov", "webm"], key=f"{key}_video_upload")
        if upl is not None:
            st.video(upl)
            return upl.getvalue(), upl.name
        return None, None

    # --- Live recording via WebRTC ---
    os.makedirs(RECORD_DIR, exist_ok=True)
    path_key = _record_path_key(key)
    if path_key not in st.session_state:
        st.session_state[path_key] = os.path.join(RECORD_DIR, f"{key}_{uuid.uuid4().hex}.mp4")
    record_path = st.session_state[path_key]

    st.caption("Press **START**, allow camera access, do a few reps, then press **STOP**. Your clip appears below once you stop.")

    def in_recorder_factory():
        return MediaRecorder(record_path)

    ctx = webrtc_streamer(
        key=f"webcam_{key}",
        mode=WebRtcMode.SENDONLY,
        in_recorder_factory=in_recorder_factory,
        media_stream_constraints={"video": True, "audio": False},
        rtc_configuration=RTC_CONFIGURATION,
    )

    recording_done = (
        not ctx.state.playing
        and os.path.exists(record_path)
        and os.path.getsize(record_path) > 0
    )
    if not recording_done:
        return None, None

    with open(record_path, "rb") as f:
        data = f.read()
    st.video(data)
    if st.button("🔁 Record again", key=f"{key}_rerecord"):
        _reset_recording(key)
        st.rerun()
    return data, os.path.basename(record_path)

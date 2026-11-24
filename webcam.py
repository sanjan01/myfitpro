"""
webcam.py — live camera capture + phone-friendly media handling for MyFitPro.

Two helpers, both returning (bytes, filename) or (None, None) so every page
can treat a live capture exactly like an uploaded file:

- photo_input(): a "Upload file" / "Use camera" switch. The camera path uses
  Streamlit's built-in st.camera_input (which already has a front/back camera
  switch on phones). Every photo is straightened using its EXIF orientation
  and resized, because phones store "portrait" as a flag rather than in the
  pixels — without this, photos can reach the AI and the gallery sideways.

- video_input(): a "Upload file" / "Record live" switch. Uploads that are too
  big for an inline Gemini request, or that are iPhone .mov files, are shrunk
  on the server to a small upright H.264 .mp4 (<=640px, 10fps, first 30s).
  Gemini samples video at about 1 frame per second, so this loses nothing the
  AI would have used. Rotation flags are applied to the pixels during the
  shrink, so portrait phone clips don't turn sideways.

  The live path uses the third-party streamlit-webrtc package, which streams
  the browser camera to the server over WebRTC and records it to an .mp4 with
  aiortc's MediaRecorder. Only a public STUN server is configured (no TURN
  relay), so on strict networks (some campus wifi, some mobile data) the
  connection can fail to start; the upload path always remains available — and
  on a phone, the upload button itself offers the native camera app. If
  streamlit-webrtc isn't installed at all, the live option simply isn't
  offered and the rest of the app keeps working.
"""

import io
import os
import uuid
from fractions import Fraction

import streamlit as st
from PIL import Image, ImageOps

try:
    from streamlit_webrtc import webrtc_streamer, WebRtcMode
    from aiortc.contrib.media import MediaRecorder
    LIVE_VIDEO_AVAILABLE = True
except Exception:  # package missing or failed to import on this host
    LIVE_VIDEO_AVAILABLE = False

try:
    import av
    VIDEO_SHRINK_AVAILABLE = True
except Exception:
    VIDEO_SHRINK_AVAILABLE = False

RECORD_DIR = os.path.join("data", "webcam_records")
RTC_CONFIGURATION = {"iceServers": [{"urls": ["stun:stun.l.google.com:19302"]}]}

# Matches body_composition.MAX_VIDEO_BYTES / form_analysis.MAX_VIDEO_BYTES.
MAX_ANALYSIS_BYTES = 15 * 1024 * 1024

PHOTO_MAX_SIDE = 1600
VIDEO_MAX_SIDE = 640
VIDEO_FPS = 10
VIDEO_MAX_SECONDS = 30


# ---------------------------------------------------------------------------
# Photos
# ---------------------------------------------------------------------------

def normalize_photo(data):
    """Returns upright, resized JPEG bytes. Applies the EXIF orientation flag
    to the pixels (phones rarely rotate the pixels themselves) and caps the
    longest side at PHOTO_MAX_SIDE. Returns the original bytes if the image
    can't be read, so an unusual file never blocks the user."""
    try:
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img)
        img = img.convert("RGB")
        img.thumbnail((PHOTO_MAX_SIDE, PHOTO_MAX_SIDE))
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=88)
        return out.getvalue()
    except Exception:
        return data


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
            return normalize_photo(shot.getvalue()), f"camera_{key}.jpg"
        return None, None

    upl = st.file_uploader(upload_label, type=["jpg", "jpeg", "png"], key=f"{key}_photo_upload")
    if upl is not None:
        data = normalize_photo(upl.getvalue())
        import photo_view
        photo_view.show_image(data)
        return data, os.path.splitext(upl.name)[0] + ".jpg"
    return None, None


# ---------------------------------------------------------------------------
# Videos
# ---------------------------------------------------------------------------

def shrink_video(data, max_side=VIDEO_MAX_SIDE, fps=VIDEO_FPS, max_seconds=VIDEO_MAX_SECONDS):
    """Re-encodes a video to an upright H.264 .mp4 with the longest side capped
    at max_side, sampled at `fps`, keeping at most the first `max_seconds`.
    Audio is dropped (the analyzers only look at movement). Returns
    (mp4_bytes, info) where info = {"seconds": float, "truncated": bool}."""
    src = av.open(io.BytesIO(data))
    try:
        vin = src.streams.video[0]
        vin.thread_type = "AUTO"

        out_buf = io.BytesIO()
        dst = av.open(out_buf, mode="w", format="mp4")
        vout = None
        n = 0
        truncated = False
        last_t = 0.0
        last_slot = -1

        for frame in src.decode(vin):
            t = frame.time
            if t is None:
                continue
            if t >= max_seconds:
                truncated = True
                break
            # Keep the first frame in each 1/fps time slot. Integer slots avoid
            # float drift (0.1 * 3 != 0.3) letting two frames into one slot.
            slot = int(t * fps + 1e-6)
            if slot <= last_slot:
                continue
            last_slot = slot
            last_t = t

            # Downscale in FFmpeg's C code first (the longest side is the same
            # before and after a 90-degree turn), then rotate the small image.
            # Rotating full-resolution frames in Python was ~2x the decode cost.
            fw, fh = frame.width, frame.height
            scale = min(1.0, max_side / max(fw, fh))
            img = frame.reformat(width=max(2, round(fw * scale)), height=max(2, round(fh * scale)),
                                 format="rgb24").to_image()
            rotation = getattr(frame, "rotation", 0) or 0
            if rotation:
                img = img.rotate(rotation, expand=True)
            w, h = img.size
            w, h = w - (w % 2), h - (h % 2)  # H.264 needs even dimensions
            if (w, h) != img.size:
                img = img.crop((0, 0, w, h))

            if vout is None:
                vout = dst.add_stream("libx264", rate=fps)
                vout.width, vout.height = w, h
                vout.pix_fmt = "yuv420p"
                vout.options = {"crf": "28", "preset": "veryfast"}

            vf = av.VideoFrame.from_image(img)
            vf.pts = n
            vf.time_base = Fraction(1, fps)
            n += 1
            for packet in vout.encode(vf):
                dst.mux(packet)

        if vout is None:
            raise ValueError("No video frames could be read from that file.")
        for packet in vout.encode():
            dst.mux(packet)
        dst.close()
        return out_buf.getvalue(), {"seconds": round(last_t + 1.0 / fps, 1), "truncated": truncated}
    finally:
        src.close()


def prepare_video(data, filename, max_bytes=MAX_ANALYSIS_BYTES):
    """Decides whether a clip needs shrinking. Returns (bytes, filename, note)
    where note is a short user-facing message, or None if nothing changed.
    Small .mp4/.webm clips pass straight through untouched."""
    ext = os.path.splitext(filename)[1].lower()
    needs_shrink = len(data) > max_bytes or ext == ".mov"
    if not needs_shrink or not VIDEO_SHRINK_AVAILABLE:
        return data, filename, None
    try:
        small, info = shrink_video(data)
    except Exception:
        # Couldn't decode it; hand back the original and let the analyzer's
        # own size check give the user a clear message if it's too large.
        return data, filename, None
    note = f"📱 Optimized your {len(data) / 1_000_000:.1f}MB clip to {len(small) / 1_000_000:.1f}MB for analysis."
    if info["truncated"]:
        note += f" Only the first {VIDEO_MAX_SECONDS} seconds are used."
    return small, os.path.splitext(filename)[0] + "_optimized.mp4", note


def _record_path_key(key):
    return f"_webcam_record_path_{key}"


def _reset_recording(key):
    path = st.session_state.pop(_record_path_key(key), None)
    if path and os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass  # stale file is harmless; a fresh path is used next time


def video_input(key, upload_label="Upload a video", max_bytes=MAX_ANALYSIS_BYTES):
    """Returns (video_bytes, filename) from either an upload or a live
    in-browser recording, or (None, None) if there isn't one yet. Previews the
    clip itself, so callers don't. Oversized or .mov uploads are optimized
    first (once per file — cached across Streamlit reruns)."""
    options = ["📁 Upload file"]
    if LIVE_VIDEO_AVAILABLE:
        options.append("🔴 Record live")
    source = st.radio(
        "Video source", options,
        horizontal=True, key=f"{key}_video_source", label_visibility="collapsed",
    )

    if source == "📁 Upload file":
        st.caption("📱 On a phone, tapping the upload button also lets you record with your camera app.")
        upl = st.file_uploader(upload_label, type=["mp4", "mov", "webm"], key=f"{key}_video_upload")
        if upl is None:
            return None, None

        cache_key = f"_prepared_video_{key}"
        file_sig = (getattr(upl, "file_id", None), upl.name, upl.size)
        cached = st.session_state.get(cache_key)
        if cached and cached[0] == file_sig:
            data, name, note = cached[1]
        else:
            with st.spinner("Preparing your video..."):
                data, name, note = prepare_video(upl.getvalue(), upl.name, max_bytes)
            st.session_state[cache_key] = (file_sig, (data, name, note))
        if note:
            st.caption(note)
        st.video(data)
        return data, name

    # --- Live recording via WebRTC ---
    os.makedirs(RECORD_DIR, exist_ok=True)
    path_key = _record_path_key(key)
    if path_key not in st.session_state:
        st.session_state[path_key] = os.path.join(RECORD_DIR, f"{key}_{uuid.uuid4().hex}.mp4")
    record_path = st.session_state[path_key]

    facing = st.radio(
        "Camera", ["🤳 Front camera", "📷 Back camera"],
        horizontal=True, key=f"{key}_facing", label_visibility="collapsed",
    )
    facing_mode = "user" if facing.startswith("🤳") else "environment"
    st.caption("Press **START**, allow camera access, do a few reps, then press **STOP**. Your clip appears below once you stop.")

    def in_recorder_factory():
        return MediaRecorder(record_path)

    ctx = webrtc_streamer(
        key=f"webcam_{key}_{facing_mode}",  # new key per camera so switching re-opens the right one
        mode=WebRtcMode.SENDONLY,
        in_recorder_factory=in_recorder_factory,
        media_stream_constraints={"video": {"facingMode": facing_mode}, "audio": False},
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

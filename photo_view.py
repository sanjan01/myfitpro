"""Show images by embedding them in the page.

On the live Streamlit Cloud app, st.image() showed a broken-image icon: the
picture is served from a separate /media URL that the browser could not load.
Embedding the bytes directly (base64) in the page avoids that URL entirely.
"""
import base64
import html

import streamlit as st


def _mime(data):
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:3] == b"GIF":
        return "image/gif"
    return "image/jpeg"


def show_image(data, caption=None, width=None, use_container_width=True, **_ignored):
    """Drop-in for st.image(bytes or uploaded file, caption=..., width=...)."""
    if hasattr(data, "getvalue"):
        data = data.getvalue()
    elif hasattr(data, "read"):
        data = data.read()
    if not data:
        st.caption("Photo not available")
        return
    b64 = base64.b64encode(data).decode()
    size = f"width:{int(width)}px;max-width:100%;" if width else "width:100%;"
    cap = (f'<div style="text-align:center;font-size:0.85rem;opacity:0.7;margin-top:4px">'
           f'{html.escape(str(caption))}</div>') if caption else ""
    st.markdown(f'<div style="margin-bottom:8px"><img src="data:{_mime(data)};base64,{b64}" '
                f'style="{size}height:auto;border-radius:12px;display:block" alt="{html.escape(str(caption or "photo"))}">'
                f'{cap}</div>', unsafe_allow_html=True)

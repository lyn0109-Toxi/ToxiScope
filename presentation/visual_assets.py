"""Local decorative scene artwork, separate from scientific content and state."""
from __future__ import annotations

import base64
from functools import lru_cache
from html import escape
import os
from pathlib import Path
import stat
import struct
import zlib

import streamlit as st

from presentation.i18n import t
from presentation.motion import motion_enabled


_ASSET_DIR = Path(__file__).resolve().parents[1] / "assets"
_MAX_ASSET_BYTES = 4 * 1024 * 1024
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"

# Only registered local files are eligible. Evidence deliberately shares the
# impurity illustration; the surrounding caption still describes its own view.
SCENE_ASSETS: dict[str, Path] = {
    scene: _ASSET_DIR / f"scene-{scene}-v1.png"
    for scene in ("structure", "impurity", "excipient", "dissolution", "project")
}
SCENE_ASSETS["evidence"] = _ASSET_DIR / "scene-impurity-v1.png"

_SCENE_COPY = {
    "structure": {
        "title": ("구조와 작용기", "Structure and functional groups"),
        "subtitle": ("분자 구조, 작용기와 연결된 참고 자료를 함께 살펴봅니다.",
                     "Explore molecular structures, functional groups and their reference context."),
    },
    "impurity": {
        "title": ("불순물 참고와 후보", "Impurity references and candidates"),
        "subtitle": ("참고 기록과 후보의 구조 및 시험 자료를 나란히 살펴봅니다.",
                     "Explore reference and candidate structures alongside their study records."),
    },
    "excipient": {
        "title": ("부형제와 제형 맥락", "Excipients in formulation context"),
        "subtitle": ("형태와 등급에 따른 물성, 환경 조건과 원문 근거를 함께 살펴봅니다.",
                     "Explore material forms, grades, properties and environmental conditions with their sources."),
    },
    "dissolution": {
        "title": ("용출 프로파일 비교", "Dissolution profile comparison"),
        "subtitle": ("시간에 따른 용출 자료와 비교 조건을 같은 화면에서 살펴봅니다.",
                     "Explore dissolution profiles and their comparison conditions together."),
    },
    "project": {
        "title": ("프로젝트와 검토 기록", "Projects and review records"),
        "subtitle": ("프로젝트의 입력 자료와 검토 기록을 한곳에서 살펴봅니다.",
                     "Explore project inputs and review records in one place."),
    },
    "evidence": {
        "title": ("근거와 출처", "Evidence and sources"),
        "subtitle": ("연결된 자료의 출처, 적용 범위와 검토 맥락을 함께 살펴봅니다.",
                     "Explore connected sources, their scope and the context of the review."),
    },
}


def _file_version(info) -> tuple[int, int, int, int]:
    return (info.st_mtime_ns, info.st_size, info.st_ctime_ns, info.st_ino)


def _is_static_png(data: bytes) -> bool:
    """Check bounded PNG framing and checksums without decoding pixels.

    APNG control/frame chunks are rejected so the file cannot animate outside
    the app's motion preference. Actual molecular drawings use separate code.
    """
    if not 45 <= len(data) <= _MAX_ASSET_BYTES or not data.startswith(_PNG_SIGNATURE):
        return False
    offset, header_seen, pixels_seen = 8, False, False
    while offset + 12 <= len(data):
        length = struct.unpack_from(">I", data, offset)[0]
        end = offset + 12 + length
        if end > len(data):
            return False
        kind = data[offset + 4:offset + 8]
        payload = data[offset + 8:offset + 8 + length]
        checksum = struct.unpack_from(">I", data, offset + 8 + length)[0]
        if zlib.crc32(kind + payload) & 0xFFFFFFFF != checksum:
            return False
        if kind in {b"acTL", b"fcTL", b"fdAT"}:
            return False
        if not header_seen:
            if kind != b"IHDR" or length != 13:
                return False
            width, height = struct.unpack_from(">II", payload)
            if not width or not height:
                return False
            header_seen = True
        elif kind == b"IHDR":
            return False
        if kind == b"IDAT" and length:
            pixels_seen = True
        if kind == b"IEND":
            return length == 0 and header_seen and pixels_seen and end == len(data)
        offset = end
    return False


@lru_cache(maxsize=6)
def _cached_asset_uri(path: str, version: tuple[int, int, int, int]) -> str | None:
    try:
        with open(path, "rb") as handle:
            if _file_version(os.fstat(handle.fileno())) != version:
                return None
            data = handle.read(_MAX_ASSET_BYTES + 1)
            if _file_version(os.fstat(handle.fileno())) != version:
                return None
    except (OSError, ValueError):
        return None
    if len(data) != version[1] or not _is_static_png(data):
        return None
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def scene_asset_uri(scene: str) -> str | None:
    """Return a registered static local PNG, or None without any lookup."""
    if not isinstance(scene, str) or scene not in SCENE_ASSETS:
        return None
    try:
        root = _ASSET_DIR.resolve(strict=True)
        candidate = Path(SCENE_ASSETS[scene]).resolve(strict=True)
        if not candidate.is_relative_to(root):
            return None
        info = candidate.stat()
        if not stat.S_ISREG(info.st_mode) or not 45 <= info.st_size <= _MAX_ASSET_BYTES:
            return None
    except (OSError, ValueError, TypeError, RuntimeError):
        return None
    return _cached_asset_uri(str(candidate), _file_version(info))


_STYLE = """<style>
.tg-scene{position:relative;isolation:isolate;overflow:hidden;min-height:144px;margin:6px 0 20px;padding:22px 25px;border:1px solid #dce9ed;border-radius:17px;background:#f2f8fa;color:#173e4e;box-sizing:border-box}
.tg-scene::after{position:absolute;inset:0;z-index:1;content:"";pointer-events:none;background:linear-gradient(90deg,#f2f8fa 0%,#f2f8fa 48%,#f2f8fad9 59%,#f2f8fa00 76%)}
.tg-scene .tg-scene-copy{position:relative;z-index:2;width:58%;max-width:650px;opacity:1;transform:none}
.tg-scene .tg-scene-title{font-size:clamp(1.15rem,2.05vw,1.55rem);font-weight:650;line-height:1.35;letter-spacing:-.025em;margin:0 0 8px;padding:0;color:#173e4e;overflow-wrap:anywhere}
.tg-scene .tg-scene-subtitle{font-size:.86rem;line-height:1.65;margin:0;padding:0;color:#496977;word-break:keep-all;overflow-wrap:anywhere}
.tg-scene .tg-scene-art{position:absolute;z-index:0;inset:0 0 0 56%;width:44%;pointer-events:none;user-select:none;overflow:hidden;background:radial-gradient(ellipse at 65% 40%,#b2dce5 0%,#d4eaf0 38%,#eaf4f7 75%)}
.tg-scene .tg-scene-art img{display:block;width:100%;height:100%;object-fit:contain;object-position:center;pointer-events:none;user-select:none}
.tg-scene .tg-scene-art[data-art-source="css-fallback"]::before,.tg-scene .tg-scene-art[data-art-source="css-fallback"]::after{position:absolute;content:"";width:105px;height:105px;border:1px solid #72acbd70;border-radius:31px;transform:rotate(24deg);right:19%;top:10%;background:#ffffff30}
.tg-scene .tg-scene-art[data-art-source="css-fallback"]::after{width:68px;height:68px;border-radius:50%;right:45%;top:46%;background:#a4d4df35}
.tg-scene[data-compact="true"]{min-height:148px;margin-bottom:16px;padding:17px 22px;border-radius:14px}
.tg-scene[data-compact="true"] .tg-scene-title{font-size:1.13rem;margin-bottom:5px}
.tg-scene[data-compact="true"] .tg-scene-subtitle{font-size:.8rem;line-height:1.55}
.tg-scene[data-motion-enabled="false"] .tg-scene-art,.tg-scene[data-motion-enabled="false"] .tg-scene-art *,.tg-scene[data-motion-enabled="false"] .tg-scene-art::before,.tg-scene[data-motion-enabled="false"] .tg-scene-art::after{animation:none!important;transition:none!important;transform:none!important}
@media(prefers-reduced-motion:reduce){.tg-scene .tg-scene-art,.tg-scene .tg-scene-art *,.tg-scene .tg-scene-art::before,.tg-scene .tg-scene-art::after{animation:none!important;transition:none!important;transform:none!important}}
@media(max-width:640px){.tg-scene{min-height:142px;padding:19px 17px;margin-bottom:16px;border-radius:14px}.tg-scene .tg-scene-copy{width:62%}.tg-scene .tg-scene-art{left:59%;width:41%}.tg-scene .tg-scene-title{font-size:1.1rem}.tg-scene .tg-scene-subtitle{font-size:.77rem;line-height:1.55}.tg-scene::after{background:linear-gradient(90deg,#f2f8fa 0%,#f2f8fa 53%,#f2f8fab3 65%,#f2f8fa00 85%)}.tg-scene[data-compact="true"]{min-height:112px;padding:15px 16px}.tg-scene[data-compact="true"] .tg-scene-title{font-size:1rem}.tg-scene[data-compact="true"] .tg-scene-subtitle{font-size:.74rem}.tg-scene .tg-scene-art[data-art-source="css-fallback"]::before{right:8%;width:78px;height:78px}.tg-scene .tg-scene-art[data-art-source="css-fallback"]::after{right:36%;width:48px;height:48px}}
</style>"""


def render_scene_banner(scene: str, *, compact: bool = False) -> None:
    """Render a localized decorative banner without altering any app data."""
    if not isinstance(scene, str) or scene not in _SCENE_COPY:
        return
    copy = _SCENE_COPY[scene]
    title = escape(t(*copy["title"]), quote=True)
    subtitle = escape(t(*copy["subtitle"]), quote=True)
    asset = scene_asset_uri(scene)
    art_source = "local-png" if asset else "css-fallback"
    image = ('<img src="' + escape(asset, quote=True) + '" alt="" aria-hidden="true" '
             'data-decorative="true" draggable="false" loading="lazy" decoding="async">') if asset else ""
    motion = str(motion_enabled() is True).lower()
    size = str(compact is True).lower()
    st.html(_STYLE + f'<section class="tg-scene" data-scene="{escape(scene, quote=True)}" '
            f'data-compact="{size}" data-motion-enabled="{motion}">'
            f'<div class="tg-scene-art" data-art-source="{art_source}" aria-hidden="true" data-decorative="true">{image}</div>'
            f'<div class="tg-scene-copy"><p class="tg-scene-title">{title}</p>'
            f'<p class="tg-scene-subtitle">{subtitle}</p></div></section>')

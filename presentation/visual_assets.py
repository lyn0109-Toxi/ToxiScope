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
        "title": ("불순물 검색", "Impurity search"),
        "subtitle": ("참고 기록과 후보의 구조 및 시험 자료를 나란히 살펴봅니다.",
                     "Explore reference and candidate structures alongside their study records."),
    },
    "excipient": {
        "title": ("부형제 검토", "Excipient review"),
        "subtitle": ("제형에서 맡는 역할과 사용 목적부터 살펴보세요. 구조·물성·환경 조건을 함께 비교할 수 있습니다.",
                     "Start with formulation roles and purposes. Compare structures, properties and environmental conditions."),
    },
    "dissolution": {
        "title": ("용출 프로파일 비교", "Dissolution profile comparison"),
        "subtitle": ("시간에 따른 용출 자료와 비교 조건을 같은 화면에서 살펴봅니다.",
                     "Explore dissolution profiles and their comparison conditions together."),
    },
    "project": {
        "title": ("프로젝트 요약", "Project overview"),
        "subtitle": ("프로젝트의 입력 자료와 검토 기록을 한곳에서 살펴봅니다.",
                     "Explore project inputs and review records in one place."),
    },
    "evidence": {
        "title": ("근거 검토", "Evidence review"),
        "subtitle": ("연결된 자료의 출처, 적용 범위와 검토 맥락을 함께 살펴봅니다.",
                     "Explore connected sources, their scope and the context of the review."),
    },
}

_SCENE_TOPICS = {
    "structure": (("구조", "Structure"), ("작용기", "Functional groups"), ("참고 자료", "References")),
    "impurity": (("물질 연결", "Substance links"), ("구조 비교", "Structure comparison"), ("시험 기록", "Study records")),
    "excipient": (("제형 역할", "Formulation roles"), ("물성", "Properties"), ("환경 조건", "Environment")),
    "dissolution": (("용출 곡선", "Profiles"), ("측정 시점", "Sampling times"), ("비교 조건", "Comparison conditions")),
    "project": (("입력 자료", "Inputs"), ("연결 결과", "Linked results"), ("검토 기록", "Review notes")),
    "evidence": (("출처", "Sources"), ("적용 범위", "Scope"), ("검토 맥락", "Review context")),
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
.tg-scene{--scene-accent:#168C94;--scene-wash:#E7F5F3;display:flex;flex-direction:column;container-type:inline-size;position:relative;isolation:isolate;overflow:hidden;min-height:216px;margin:6px 0 22px;padding:25px 28px;border:1px solid #D4E3E9;border-radius:22px;background:#FFF;color:#173E4E;box-sizing:border-box;box-shadow:0 8px 24px #163B4B06}
.tg-scene[data-scene="structure"]{--scene-accent:#27718F;--scene-wash:#E6F2F8}
.tg-scene[data-scene="impurity"],.tg-scene[data-scene="evidence"]{--scene-accent:#65589B;--scene-wash:#F0EDF8}
.tg-scene[data-scene="dissolution"]{--scene-accent:#367CA4;--scene-wash:#E8F3FC}
.tg-scene[data-scene="project"]{--scene-accent:#946B2C;--scene-wash:#F8F1E4}
.tg-scene::after{position:absolute;left:0;top:24px;bottom:24px;width:4px;z-index:1;content:"";border-radius:0 4px 4px 0;pointer-events:none;background:var(--scene-accent)}
.tg-scene .tg-scene-copy{position:relative;z-index:2;width:64%;max-width:680px;opacity:1;animation:none;transform:none}
.tg-scene-eyebrow{display:block;margin:0 0 8px;color:var(--scene-accent);font-size:12px;font-weight:700;letter-spacing:.04em;line-height:1.5}
.tg-scene .tg-scene-title{font-size:clamp(24px,2.3vw,30px);font-weight:750;line-height:1.35;letter-spacing:-.035em;margin:0 0 10px;padding:0;color:#173E4E;overflow-wrap:anywhere}
.tg-scene .tg-scene-subtitle{font-size:15px;line-height:1.75;margin:0;padding:0;color:#385866;word-break:keep-all;overflow-wrap:anywhere}
.tg-scene-topics{display:flex;gap:7px;flex-wrap:wrap;margin:16px 0 0;padding:0;list-style:none;max-width:100%}
.tg-scene-topics li{display:inline-flex;align-items:center;gap:7px;min-width:0;max-width:100%;padding:5px 10px;border:1px solid #DCE8ED;border-radius:8px;background:#F8FBFC;color:#355767;font-size:13px;font-weight:600;line-height:1.6;overflow-wrap:anywhere}
.tg-scene-topics li::before{content:"";width:5px;height:5px;flex:0 0 5px;border-radius:50%;background:var(--scene-accent);pointer-events:none}
.tg-scene .tg-scene-art{position:absolute;order:1;z-index:0;inset:12px 12px 12px 67%;width:calc(33% - 12px);border-radius:17px;pointer-events:none;user-select:none;overflow:hidden;background:radial-gradient(ellipse at 50% 44%,var(--scene-wash) 0%,#F8FBFC 80%);box-shadow:inset 0 0 0 1px #163B4B08}
.tg-scene .tg-scene-art img{position:relative;z-index:1;display:block;width:100%;height:100%;padding:8px;box-sizing:border-box;object-fit:contain;object-position:center;pointer-events:none;user-select:none}
.tg-scene-orbit{position:absolute;z-index:0;top:18%;left:12%;width:76%;height:64%;box-sizing:border-box;border:1px solid #8FB8C35C;border-radius:50%;pointer-events:none}
.tg-scene-orbit-dot{pointer-events:none}
.tg-scene .tg-scene-art[data-art-source="css-fallback"]::before,.tg-scene .tg-scene-art[data-art-source="css-fallback"]::after{position:absolute;content:"";width:105px;height:105px;border:1px solid #72ACBD70;border-radius:31px;transform:rotate(24deg);right:19%;top:10%;background:#FFFFFF60}
.tg-scene .tg-scene-art[data-art-source="css-fallback"]::after{width:68px;height:68px;border-radius:50%;right:45%;top:46%;background:#A4D4DF35}
.tg-scene[data-compact="true"]{min-height:192px;margin:0 0 14px;padding:22px 26px;border-radius:19px}
.tg-scene[data-compact="true"] .tg-scene-title{font-size:26px}
.tg-scene[data-motion-enabled="false"] .tg-scene-art,.tg-scene[data-motion-enabled="false"] .tg-scene-art *,.tg-scene[data-motion-enabled="false"] .tg-scene-art::before,.tg-scene[data-motion-enabled="false"] .tg-scene-art::after{animation:none!important;transition:none!important;transform:none!important}
@media(prefers-reduced-motion:reduce){.tg-scene .tg-scene-art,.tg-scene .tg-scene-art *,.tg-scene .tg-scene-art::before,.tg-scene .tg-scene-art::after{animation:none!important;transition:none!important;transform:none!important}}
@container(max-width:520px){.tg-scene .tg-scene-copy{width:100%;max-width:100%}.tg-scene .tg-scene-art{position:relative;inset:auto;width:100%;height:142px;flex:0 0 142px;margin-top:16px;border-radius:13px}.tg-scene-orbit{left:26%;width:48%}}
@media(max-width:640px){.tg-scene,.tg-scene[data-compact="true"]{display:flex;flex-direction:column;min-height:0;padding:20px 18px;margin-bottom:16px;border-radius:17px}.tg-scene .tg-scene-copy{width:100%;max-width:100%}.tg-scene .tg-scene-art{position:relative;inset:auto;width:100%;height:142px;flex:0 0 142px;margin-top:16px;border-radius:13px}.tg-scene .tg-scene-title,.tg-scene[data-compact="true"] .tg-scene-title{font-size:24px}.tg-scene .tg-scene-subtitle{font-size:15px;line-height:1.7}.tg-scene-topics{margin-top:12px;gap:6px}.tg-scene-topics li{padding:4px 8px}.tg-scene-orbit{left:26%;width:48%}.tg-scene .tg-scene-art[data-art-source="css-fallback"]::before{right:28%;width:78px;height:78px}.tg-scene .tg-scene-art[data-art-source="css-fallback"]::after{right:48%;width:48px;height:48px}}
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
    topics = ''.join('<li>' + escape(t(*topic)) + '</li>' for topic in _SCENE_TOPICS[scene])
    eyebrow = escape(t("검토 워크벤치", "REVIEW WORKBENCH"))
    topic_label = escape(t("이 화면의 검토 항목", "Review topics in this view"), quote=True)
    st.html(_STYLE + f'<section class="tg-scene" data-scene="{escape(scene, quote=True)}" '
            f'data-compact="{size}" data-motion-enabled="{motion}">'
            f'<div class="tg-scene-art" data-art-source="{art_source}" aria-hidden="true" data-decorative="true">'
            '<span class="tg-scene-orbit" aria-hidden="true"><span class="tg-scene-orbit-dot"></span></span>' + image + '</div>'
            f'<div class="tg-scene-copy"><span class="tg-scene-eyebrow">{eyebrow}</span><h2 class="tg-scene-title">{title}</h2>'
            f'<p class="tg-scene-subtitle">{subtitle}</p><ul class="tg-scene-topics" aria-label="{topic_label}">{topics}</ul></div></section>')

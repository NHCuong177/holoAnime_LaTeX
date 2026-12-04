#!/usr/bin/env python3
r"""
Công cụ tự động nhận diện, sắp xếp và cập nhật danh sách nhân vật (\emp{...})
trong phần tiêu đề các tập truyện LaTeX theo chuẩn Material/debut_order.md.

Hai vùng nhận diện (lấy mốc \omk):
  1. Truyện chính (mặc định):
     % Dòng thứ tư: Nhân vật xuất hiện
      & {\caviar{\fontsize{14pt}{14pt}\selectfont Nhân vật: \emp{...}}}
  2. Truyện phụ (CHỈ những nhân vật chỉ xuất hiện sau \omk, không xuất hiện ở truyện chính):
     % Dòng thứ năm (nếu có): Nhân vật chỉ xuất hiện trong Omake
      & {\abv Truyện phụ:} \emp{...}
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple


# Bảo đảm hiển thị tiếng Việt UTF-8 sạch sẽ trên Windows console
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = Path(__file__).resolve().parent
ALIASES_PATH = TOOLS_DIR / "character_aliases.json"
DEBUT_ORDER_PATH = REPO_ROOT / "Material" / "debut_order.md"
CHARACTER_DIR = REPO_ROOT / "Character"

SKIP_FILENAMES = {"main.tex", "intro.tex", "end.tex", "media_embed.tex"}


# Các cụm từ trước tên nhân vật cho thấy nhân vật chỉ đang được NHẮC TỚI / HỒI TƯỞNG / XEM ẢNH
MENTION_BEFORE_RE = re.compile(
    r"(?:"
    r"nhắc\s+(?:đến|tới|lại)(?:\s+chuyện(?:\s+\w+){0,4})?|"
    r"chuyện\s+cứu(?:\s+\w+){0,3}|"
    r"nhớ\s+(?:về|đến|tới|lại)|"
    r"kể\s+(?:về|lại)|"
    r"nghe\s+(?:kể|nhắc)|"
    r"về\s+phía|"
    r"trước\s+đây\s+của|"
    r"tên\s+(?:gọi\s+)?(?:là\s+)?|"
    r"mang\s+tên|"
    r"tự\s+xưng(?:\s+là)?|"
    r"giả\s+(?:làm|dạng)|"
    r"đóng\s+(?:giả|vai)|"
    r"vẽ\s+(?:nguệch\s+ngoạc\s+)?(?:hình|khuôn\s+mặt)?\s*(?:của)?|"
    r"bạn\s+thân\s+như(?:\s+[\w+-]+\s+(?:hay|và))?|"
    r"thành\s+viên\s+(?:mới\s+)?như|"
    r"cấp\s+cao\s+như|"
    r"những\s+kẻ\s+cầm\s+đầu(?:\s+cấp\s+cao)?\s+như|"
    r"giống(?:\s+hệt)?|"
    r"từ\s+việc|"
    r"(?:tiềm\s+lực|công\s+nghệ|thể\s+thuật|mạng\s+lưới|tài\s+năng|quy\s+trình|lịch\s+(?:diễn|tập|trình|học|quay)|phòng\s+(?:lab|thí\s+nghiệm)|dữ\s+liệu|bài\s+kiểm\s+tra)\s+(?:[^.,;!?\n]{0,30}\s+)?của|"
    r"do\s+(?:một\s+tay\s+(?:nhà\s+nghiên\s+cứu\s+)?)?|"
    r"trò\s+(?:hề|ảo\s+thuật)(?:\s+quái\s+đản)?\s+của|"
    r"đặc\s+trưng\s+(?:của|như)|"
    r"chiến\s+dịch\s+[^.,;!?\n]{0,35}\s+(?:cho|của)|"
    r"dành\s+riêng\s+cho|"
    r"gửi\s+lời\s+hỏi\s+thăm(?:\s+của\s+\w+)?\s+tới|"
    r"(?:tấm|bức)\s+(?:ảnh|tranh)\s+[^.,;!?\n]{0,35}\s+(?:của|chụp|vẽ)|"
    r"tạo\s+tác\s+[^.,;!?\n]{0,35}\s+của|"
    r"hỏi\s+han\s+[^.,;!?\n]{0,30}\s+(?:về|với)|"
    r"liên\s+quan\s+đến|"
    r"nguồn\s+gốc\s+(?:từ|của)|"
    r"(?:quanh\s+quẩn|ở)\s+trên\s+phòng\s+(?:cùng\s+(?:chị\s+gái\s+)?)?"
    r")\s*$",
    re.IGNORECASE,
)

# Các cụm từ sau tên nhân vật cho thấy đây là nhắc tới / quá khứ / vắng mặt
MENTION_AFTER_RE = re.compile(
    r"^\s*(?:"
    r"vừa\s+tạo\s+ra|"
    r"tạo\s+ra|"
    r"hồi\s+(?:đó|ấy|trước|năm\s+ngoái)|"
    r"năm\s+(?:ngoái|nào|xưa)|"
    r"từng\s+(?:nhắc|nói|thốt|bước|đưa|tạo|làm)|"
    r"bên\s+nhánh|"
    r"ở\s+bên\s+tổ\s+chức|"
    r"sở\s+hữu\s+bộ\s+óc|"
    r"sẽ\s+không\s+bao\s+giờ|"
    r"đào\s+trộm|"
    r"hôm\s+nay\s+chị\s+ấy\s+hơi\s+mệt|"
    r"đang\s+ngủ|"
    r"vắng\s+mặt"
    r")\b",
    re.IGNORECASE,
)

# Ngữ cảnh đoạn văn mô tả ảnh/tranh/slide hoặc hồi tưởng quá khứ
PHOTO_OR_MEMORY_CONTEXT_RE = re.compile(
    r"(?:"
    r"\b(?:bức|tấm|loạt|thư\s+mục|khung|góc)\s+ảnh\b|"
    r"\bảnh\s+tài\s+liệu\b|"
    r"\bslide\s+tiếp\s+theo\b|"
    r"\bbức\s+tranh\b|"
    r"\bbuổi\s+tiệc\s+sinh\s+nhật\s+tôi\b.*\bnăm\s+ngoái\b|"
    r"\bhồi\s+(?:sinh\s+nhật|tháng\s+trước|năm\s+ngoái|đó)\b|"
    r"\btrong\s+(?:ảnh|tấm\s+ảnh|bức\s+ảnh|ký\s+ức|quá\s+khứ|giấc\s+mơ)\b|"
    r"\bmàn\s+hình\s+điện\s+tử\b|"
    r"\bchớp\s+được\b|"
    r"\btrong\s+mắt\s+mọi\s+người\s+khi\s+ấy\b"
    r")",
    re.IGNORECASE,
)

# Động từ hành động / phát ngôn trực tiếp gắn liền với nhân vật có mặt thực sự
ACTION_CUE_RE = re.compile(
    r"^\s*(?:và\s+[A-Z][\w+-]*(?:\s+[A-Z][\w+-]*)?\s+|với\s+[^.,!?\n]{1,60},\s*)?(?:(?:vừa|cũng|lập\s+tức|khẽ|vội(?:\s+vàng)?|chầm\s+chậm|từ\s+tốn|lặng\s+lẽ|hớn\s+hở|hào\s+hứng|bình\s+(?:tĩnh|thản)|điềm\s+(?:tĩnh|đạm|nhiên)|bất\s+ngờ|liền|bỗng(?:\s+nhiên)?)\s+)*"
    r"(?:"
    r":\s*<Q>|"
    r"(?<![A-Za-zÀ-ỹ])(?:"
    r"nói|đáp|hỏi|cười|nhìn|liếc|bước|đứng|ngồi|gật|lắc|thở|chạy|quay|mở|cầm|giơ|"
    r"kêu|hét|gào|thì\s+thầm|nhăn|khoanh|vẫy|gõ|đặt|nhấc|lẩm\s+bẩm|bật|ngẩng|"
    r"cúi|xoa|vỗ|kéo|ôm|nhảy|lao|cất\s+giọng|lên\s+tiếng|tiếp\s+lời|chen\s+ngang|"
    r"phụ\s+họa|báo\s+cáo|tuyên\s+bố|chớp\s+mắt|nhướng\s+mày|cau\s+mày|mím\s+môi|"
    r"khoác|mặc|diện|đeo|rút|đưa\s+tay|nhún\s+vai|nâng|uống|nhấp|gắp|ngáp|"
    r"nghe\s+thấy|trông\s+thấy|bắt\s+gặp|bước\s+ra|bước\s+vào|xuất\s+hiện|trở\s+về|"
    r"vang\s+lên|phát\s+(?:ra|sáng|tín\s+hiệu)|hiển\s+thị|nhăn\s+mặt|đổ\s+mồ\s+hôi"
    r")(?![A-Za-zÀ-ỹ])"
    r")",
    re.IGNORECASE,
)


@dataclass
class CharacterSpec:
    id: str
    debut_name: str
    group: int
    sub_order: int
    default_icon: str
    phase1_icon: Optional[str]
    known_icons: List[str]
    patterns: List[re.Pattern]
    pov_patterns: List[re.Pattern]
    fallback_order: Optional[Tuple[int, float]] = None


@dataclass
class DetectionEvidence:
    char_id: str
    via_pov: bool = False
    via_model: bool = False
    narrative_action_hits: int = 0
    narrative_plain_hits: int = 0
    narrative_mention_hits: int = 0
    narrative_photo_hits: int = 0
    dialogue_hits: int = 0

    @property
    def is_confirmed(self) -> bool:
        if self.via_pov or self.via_model:
            return True
        if self.narrative_action_hits >= 1:
            return True
        if self.narrative_plain_hits >= 2:
            return True
        if self.narrative_plain_hits == 1 and self.dialogue_hits >= 1:
            return True
        return False

    @property
    def is_suspected(self) -> bool:
        if self.is_confirmed:
            return False
        return (
            self.narrative_plain_hits > 0
            or self.narrative_mention_hits > 0
            or self.narrative_photo_hits > 0
            or self.dialogue_hits > 0
        )

    def summary_tag(self) -> str:
        parts = []
        if self.via_pov:
            parts.append("POV")
        if self.via_model:
            parts.append("model")
        if self.narrative_action_hits:
            parts.append(f"hành động x{self.narrative_action_hits}")
        if self.narrative_plain_hits:
            parts.append(f"truyện x{self.narrative_plain_hits}")
        if self.narrative_photo_hits:
            parts.append(f"ảnh/ký ức x{self.narrative_photo_hits}")
        if self.narrative_mention_hits:
            parts.append(f"nhắc tới x{self.narrative_mention_hits}")
        if self.dialogue_hits:
            parts.append(f"thoại x{self.dialogue_hits}")
        return ", ".join(parts)


def read_text_preserve_eol(path: Path) -> str:
    with open(path, "r", encoding="utf-8", newline="") as f:
        return f.read()


def write_text_preserve_eol(path: Path, text: str) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def load_debut_order(debut_path: Path) -> Dict[str, Tuple[int, float]]:
    """Đọc Material/debut_order.md và trả về map {tên_nhân_vật: (nhóm, số_thứ_tự)}."""
    ranks: Dict[str, Tuple[int, float]] = {}
    if not debut_path.is_file():
        raise FileNotFoundError(f"Không tìm thấy file thứ tự debut: {debut_path}")

    current_group: Optional[int] = None
    lines = debut_path.read_text(encoding="utf-8").splitlines()
    for raw_line in lines:
        line = raw_line.strip()
        if line.startswith("# "):
            heading = line[2:].strip().lower()
            if "nhân vật gốc" in heading:
                current_group = 0
            elif heading.startswith("hololive"):
                current_group = 1
            elif heading.startswith("holostars"):
                current_group = 2
            elif "cựu thành viên" in heading:
                current_group = 3
            else:
                current_group = 4
            continue

        if current_group is None or not line.startswith("|"):
            continue
        if "---" in line or "Nhóm / Thế hệ" in line or "| STT |" in line:
            continue

        cells = [c.strip() for c in line.strip("|").split("|")]
        if current_group in (0, 1, 2) and len(cells) >= 2:
            entries = re.split(r"<br\s*/?>", cells[1])
            for entry in entries:
                entry = entry.strip()
                m = re.match(r"^(.+?)\s*\((\d+)\)\s*$", entry)
                if m:
                    name = m.group(1).strip()
                    num = float(m.group(2))
                    ranks[name] = (current_group, num)
        elif current_group == 3 and len(cells) >= 2:
            m_num = re.search(r"\*\*(\d+)\*\*", cells[0])
            m_name = re.search(r"\*\*(.+?)\*\*", cells[1])
            if m_num and m_name:
                ranks[m_name.group(1).strip()] = (3, float(m_num.group(1)))

    return ranks


def load_registry(aliases_path: Path) -> Tuple[List[CharacterSpec], Dict[str, CharacterSpec], Dict[str, CharacterSpec]]:
    """Tải danh sách nhân vật từ Tools/character_aliases.json."""
    if not aliases_path.is_file():
        raise FileNotFoundError(f"Không tìm thấy file cấu hình: {aliases_path}")
    data = json.loads(aliases_path.read_text(encoding="utf-8"))
    specs: List[CharacterSpec] = []
    by_id: Dict[str, CharacterSpec] = {}
    by_icon: Dict[str, CharacterSpec] = {}

    for item in data["characters"]:
        patterns = [re.compile(p) for p in item["patterns"]]
        pov_pats = [re.compile(p) for p in item.get("pov_patterns", item["patterns"])]
        fb = tuple(item["fallback_order"]) if "fallback_order" in item else None
        spec = CharacterSpec(
            id=item["id"],
            debut_name=item["debut_name"],
            group=int(item["group"]),
            sub_order=int(item.get("sub_order", 0)),
            default_icon=item["default_icon"],
            phase1_icon=item.get("phase1_icon"),
            known_icons=list(item.get("known_icons", [item["default_icon"]])),
            patterns=patterns,
            pov_patterns=pov_pats,
            fallback_order=fb,  # type: ignore[arg-type]
        )
        specs.append(spec)
        by_id[spec.id] = spec
        for ic in spec.known_icons:
            by_icon[ic] = spec

    return specs, by_id, by_icon


def load_valid_icons(character_dir: Path) -> set[str]:
    if not character_dir.is_dir():
        return set()
    return {
        p.stem
        for p in character_dir.glob("*.png")
        if not p.stem.endswith("_model")
    }


def is_sc_book(file_path: Path) -> bool:
    parts = [p.lower() for p in file_path.parts]
    return "sc" in parts


def is_phase1_book(file_path: Path) -> bool:
    """Suy luận xem tập truyện dùng icon Phase 1 hay Phase 2 (nếu chưa có sẵn trong file)."""
    parts_lower = [p.lower() for p in file_path.parts]
    if "phase1" in parts_lower:
        return True
    if any(b in parts_lower for b in ("booka", "booker", "booknj1", "bookt", "bookv")):
        return True
    if "bookd" in parts_lower:
        m = re.match(r"D-(\d+)", file_path.stem, re.IGNORECASE)
        if m:
            num = int(m.group(1))
            return num <= 8 or num == 16
    return False


def get_sort_key(
    char_id_or_icon: str,
    by_id: Dict[str, CharacterSpec],
    by_icon: Dict[str, CharacterSpec],
    debut_ranks: Dict[str, Tuple[int, float]],
    sc_mode: bool,
    original_index: int = 999,
) -> Tuple[int, float, int, int]:
    spec = by_id.get(char_id_or_icon) or by_icon.get(char_id_or_icon)
    if spec is None:
        return (4, float(original_index), 0, original_index)

    if sc_mode and spec.id == "kaiho":
        return (0, 0.5, 0, original_index)

    if spec.debut_name in debut_ranks:
        grp, ord_num = debut_ranks[spec.debut_name]
        return (grp, ord_num, spec.sub_order, original_index)

    if spec.fallback_order is not None:
        return (spec.fallback_order[0], spec.fallback_order[1], spec.sub_order, original_index)

    return (spec.group, 900.0 + original_index, spec.sub_order, original_index)


def strip_latex_comments(text: str) -> str:
    """Xóa comment % (giữ nguyên số dòng và giữ \\%)."""
    out_lines = []
    for line in text.splitlines(keepends=True):
        cleaned = re.sub(r"(?<!\\)%.*", "", line)
        out_lines.append(cleaned)
    return "".join(out_lines)


def find_matching_brace(text: str, open_idx: int) -> int:
    """Tìm vị trí dấu '}' đóng tương ứng với '{' tại open_idx."""
    depth = 0
    i = open_idx
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n:
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def strip_summary_txtbx(text: str) -> str:
    """Xóa khung \\txtbx[...]{...Tóm tắt:...} bằng đếm ngoặc nhọn cân bằng."""
    idx = 0
    out: List[str] = []
    while idx < len(text):
        m = re.search(r"\\txtbx\b", text[idx:])
        if not m:
            out.append(text[idx:])
            break
        start = idx + m.start()
        pos = idx + m.end()
        while pos < len(text) and text[pos].isspace():
            pos += 1
        if pos < len(text) and text[pos] == "[":
            end_opt = text.find("]", pos)
            if end_opt != -1:
                pos = end_opt + 1
                while pos < len(text) and text[pos].isspace():
                    pos += 1
        if pos < len(text) and text[pos] == "{":
            close_idx = find_matching_brace(text, pos)
            if close_idx != -1:
                inner = text[pos + 1 : close_idx]
                if "Tóm tắt:" in inner:
                    out.append(text[idx:start])
                    idx = close_idx + 1
                    continue
        out.append(text[idx : idx + m.end()])
        idx += m.end()
    return "".join(out)


def mask_non_prose_commands(text: str) -> str:
    """Che các tham số file/URL của \\img, \\gif, \\vid, \\href, \\label, \\color để tránh nhận nhầm."""
    text = re.sub(r"\\(?:imgc?|pictdum)\s*(?:\[[^\]]*\])?\s*\{[^}]*\}", " ", text)
    text = re.sub(r"\\(?:gif|vid)\s*(?:\[[^\]]*\])?(?:\s*\{[^}]*\}){2,3}", " ", text)
    text = re.sub(r"\\href\s*\{[^}]*\}", r"\\href{}", text)
    text = re.sub(r"\\(?:label|color|textcolor|lang|stpt|stcap)\s*\{[^}]*\}", " ", text)
    return text


def split_narrative_and_dialogue(text: str) -> Tuple[str, str]:
    """Tách văn bản ngoài ngoặc kép (narrative_masked) và bên trong ``...'' (dialogue_text).
    Tự động đặt lại quote_depth = 0 ở mỗi ranh giới đoạn (dòng trống) để lỗi thiếu dấu '' ở 1 đoạn không lan sang toàn tập.
    """
    narrative_chars: List[str] = []
    dialogue_chars: List[str] = []
    quote_depth = 0
    i = 0
    n = len(text)

    while i < n:
        # Reset quote_depth tại dòng trống (ranh giới đoạn văn)
        if text[i] == "\n":
            j = i + 1
            while j < n and text[j] in " \t\r":
                j += 1
            if j < n and text[j] == "\n":
                quote_depth = 0
                narrative_chars.append(text[i])
                i += 1
                continue

        if text[i : i + 2] == "``":
            quote_depth += 1
            if quote_depth == 1:
                narrative_chars.append(" <Q> ")
            i += 2
            continue
        if text[i : i + 2] == "''" and quote_depth > 0:
            quote_depth -= 1
            if quote_depth == 0:
                dialogue_chars.append(" ")
            i += 2
            continue

        if quote_depth > 0:
            dialogue_chars.append(text[i])
        else:
            narrative_chars.append(text[i])
        i += 1

    return "".join(narrative_chars), "".join(dialogue_chars)


def is_game_false_positive(window_before: str, window_after: str) -> bool:
    if re.search(r"\b(?:chơi|tựa|trò|màn|làm|vào|về|một|cái|trong)\s+$", window_before, re.IGNORECASE):
        return True
    if re.match(r"^\s+(?:thủ|show|console|online|offline|mobile|mới|cũ)\b", window_after, re.IGNORECASE):
        return True
    return False


def get_paragraph_context(text: str, start: int, end: int) -> str:
    left_sep = text.rfind("\n\n", 0, start)
    right_sep = text.find("\n\n", end)
    return text[(left_sep + 2 if left_sep != -1 else 0) : (right_sep if right_sep != -1 else len(text))]


def analyze_story_segment(
    segment_text: str,
    specs: Sequence[CharacterSpec],
    by_icon: Dict[str, CharacterSpec],
) -> Dict[str, DetectionEvidence]:
    """Phân tích một đoạn truyện (đã bỏ comment và tóm tắt) để thu thập bằng chứng nhân vật."""
    results: Dict[str, DetectionEvidence] = {}

    def get_ev(cid: str) -> DetectionEvidence:
        if cid not in results:
            results[cid] = DetectionEvidence(char_id=cid)
        return results[cid]

    # 1. Kiểm tra \pov{...}
    for m in re.finditer(r"\\pov\s*\{([^}]+)\}", segment_text):
        pov_inner = m.group(1)
        for spec in specs:
            if any(p.search(pov_inner) for p in spec.pov_patterns):
                get_ev(spec.id).via_pov = True

    # 2. Kiểm tra \model / \modelc
    for m in re.finditer(r"\\modelc?\s*(?:\[[^\]]*\])?\s*(?:\{[^}]*\}\s*){3}\{([^}]+)\}", segment_text):
        raw_icon = m.group(1).strip()
        if raw_icon in by_icon:
            get_ev(by_icon[raw_icon].id).via_model = True
        else:
            stem = re.sub(r"[12]$", "", raw_icon)
            if stem in by_icon:
                get_ev(by_icon[stem].id).via_model = True

    # Che \pov, \model và các lệnh không phải văn xuôi
    prose = re.sub(r"\\pov\s*\{[^}]+\}", " ", segment_text)
    prose = re.sub(r"\\modelc?\s*(?:\[[^\]]*\])?\s*(?:\{[^}]*\}\s*){4}", " ", prose)
    prose = mask_non_prose_commands(prose)

    narrative_text, dialogue_text = split_narrative_and_dialogue(prose)

    # 3. Quét văn xuôi ngoài ngoặc kép & trong ngoặc kép cho từng nhân vật
    for spec in specs:
        n_spans: List[Tuple[int, int]] = []
        for pat in spec.patterns:
            for m in pat.finditer(narrative_text):
                n_spans.append((m.start(), m.end()))

        # Gộp các span chồng lấn nếu nhiều regex của cùng 1 nhân vật khớp cùng chỗ
        n_spans.sort()
        merged_spans: List[Tuple[int, int]] = []
        for s, e in n_spans:
            if merged_spans and s < merged_spans[-1][1]:
                merged_spans[-1] = (merged_spans[-1][0], max(merged_spans[-1][1], e))
            else:
                merged_spans.append((s, e))

        for s, e in merged_spans:
            before = narrative_text[max(0, s - 60) : s]
            after = narrative_text[e : min(len(narrative_text), e + 70)]
            if spec.id == "game" and is_game_false_positive(before, after):
                continue

            ev = get_ev(spec.id)
            para = get_paragraph_context(narrative_text, s, e)
            if MENTION_BEFORE_RE.search(before) or MENTION_AFTER_RE.search(after):
                ev.narrative_mention_hits += 1
            elif PHOTO_OR_MEMORY_CONTEXT_RE.search(para):
                ev.narrative_photo_hits += 1
            elif ACTION_CUE_RE.search(after) and (
                not re.search(r"của\s+$", before, re.IGNORECASE)
                or re.search(r"(?:tiếng|giọng(?:\s+nói)?)\s+(?:[^.,\n]{0,25}\s+)?của\s+$", before, re.IGNORECASE)
            ):
                ev.narrative_action_hits += 1
            else:
                ev.narrative_plain_hits += 1

        # Đếm trong hội thoại
        d_spans: List[Tuple[int, int]] = []
        for pat in spec.patterns:
            for m in pat.finditer(dialogue_text):
                d_spans.append((m.start(), m.end()))
        d_spans.sort()
        merged_d: List[Tuple[int, int]] = []
        for s, e in d_spans:
            if merged_d and s < merged_d[-1][1]:
                merged_d[-1] = (merged_d[-1][0], max(merged_d[-1][1], e))
            else:
                merged_d.append((s, e))

        for s, e in merged_d:
            before = dialogue_text[max(0, s - 30) : s]
            after = dialogue_text[e : min(len(dialogue_text), e + 30)]
            if spec.id == "game" and is_game_false_positive(before, after):
                continue
            get_ev(spec.id).dialogue_hits += 1

    return results


def parse_existing_header_icons(content: str) -> Tuple[List[str], List[str], bool]:
    """
    Trích danh sách icon \\emp{...} hiện có trong header tập truyện.
    Trả về: (main_icons, omake_icons, is_special_nonlist_header)
    """
    table_end = content.find(r"\end{table}")
    header = content[:table_end] if table_end != -1 else "\n".join(content.splitlines()[:45])

    main_icons: List[str] = []
    omake_icons: List[str] = []
    is_special = False

    for raw_line in header.splitlines():
        no_comment = re.sub(r"(?<!\\)%.*", "", raw_line)
        if "Nhân vật:" in no_comment:
            if re.search(r"Nhân vật:\s*(?:Theo từng|Tất cả|Toàn bộ)", no_comment):
                is_special = True
            else:
                main_icons = re.findall(r"\\emp\{([^}]+)\}", no_comment)
        elif "Truyện phụ:" in no_comment:
            omake_icons = re.findall(r"\\emp\{([^}]+)\}", no_comment)

    return main_icons, omake_icons, is_special


def resolve_icon(
    char_id: str,
    existing_by_char: Dict[str, str],
    by_id: Dict[str, CharacterSpec],
    file_path: Path,
    valid_icons: set[str],
) -> str:
    if char_id in existing_by_char:
        return existing_by_char[char_id]

    spec = by_id.get(char_id)
    if spec is None:
        return char_id

    if is_phase1_book(file_path) and spec.phase1_icon:
        chosen = spec.phase1_icon
    else:
        chosen = spec.default_icon

    if valid_icons and chosen not in valid_icons:
        for alt in spec.known_icons:
            if alt in valid_icons:
                return alt
    return chosen


def detect_for_standard_episode(
    content: str,
    file_path: Path,
    specs: Sequence[CharacterSpec],
    by_id: Dict[str, CharacterSpec],
    by_icon: Dict[str, CharacterSpec],
    debut_ranks: Dict[str, Tuple[int, float]],
    valid_icons: set[str],
    include_suspected: bool = False,
) -> Tuple[List[str], List[str], List[Tuple[str, str]], List[Tuple[str, str]]]:
    """
    Phân tích 1 tập truyện tiêu chuẩn.
    Trả về:
      (sorted_main_icons, sorted_omake_icons, main_suspected, omake_suspected)
    """
    content = content.replace("\r\n", "\n")
    table_end = content.find(r"\end{table}")
    body_raw = content[table_end + len(r"\end{table}") :] if table_end != -1 else content
    body_clean = strip_summary_txtbx(strip_latex_comments(body_raw))

    m_omk = re.search(r"\\omk(?![A-Za-z])", body_clean)
    if m_omk:
        main_body = body_clean[: m_omk.start()]
        omake_body = body_clean[m_omk.end() :]
    else:
        main_body = body_clean
        omake_body = ""

    main_ev = analyze_story_segment(main_body, specs, by_icon)
    omake_ev = analyze_story_segment(omake_body, specs, by_icon) if omake_body.strip() else {}

    existing_main, existing_omake, _ = parse_existing_header_icons(content)
    existing_by_char: Dict[str, str] = {}
    for ic in existing_main + existing_omake:
        if ic in by_icon and by_icon[ic].id not in existing_by_char:
            existing_by_char[by_icon[ic].id] = ic

    main_char_ids: List[str] = []
    main_suspected: List[Tuple[str, str]] = []
    for cid, ev in main_ev.items():
        if ev.is_confirmed or (include_suspected and ev.is_suspected):
            main_char_ids.append(cid)
        elif ev.is_suspected:
            main_suspected.append((cid, ev.summary_tag()))

    # Bảo toàn icon cũ không có trong character_aliases.json (ví dụ nhân vật phụ VTuber ngoài debut_order)
    unknown_main_icons: List[Tuple[int, str]] = []
    for idx, ic in enumerate(existing_main):
        if ic not in by_icon:
            unknown_main_icons.append((idx, ic))

    omake_char_ids: List[str] = []
    omake_suspected: List[Tuple[str, str]] = []
    main_set = set(main_char_ids)
    for cid, ev in omake_ev.items():
        if cid in main_set:
            continue
        if ev.is_confirmed or (include_suspected and ev.is_suspected):
            omake_char_ids.append(cid)
        elif ev.is_suspected:
            omake_suspected.append((cid, ev.summary_tag()))

    unknown_omake_icons: List[Tuple[int, str]] = []
    for idx, ic in enumerate(existing_omake):
        if ic not in by_icon and ic not in [u[1] for u in unknown_main_icons]:
            unknown_omake_icons.append((idx, ic))

    sc_mode = is_sc_book(file_path)

    main_icons_resolved = [
        resolve_icon(cid, existing_by_char, by_id, file_path, valid_icons)
        for cid in main_char_ids
    ] + [ic for _, ic in unknown_main_icons]

    omake_icons_resolved = [
        resolve_icon(cid, existing_by_char, by_id, file_path, valid_icons)
        for cid in omake_char_ids
    ] + [ic for _, ic in unknown_omake_icons]

    sorted_main = sort_icons(main_icons_resolved, by_id, by_icon, debut_ranks, sc_mode)
    sorted_omake = sort_icons(omake_icons_resolved, by_id, by_icon, debut_ranks, sc_mode)

    main_suspected.sort(key=lambda x: get_sort_key(x[0], by_id, by_icon, debut_ranks, sc_mode))
    omake_suspected.sort(key=lambda x: get_sort_key(x[0], by_id, by_icon, debut_ranks, sc_mode))

    return sorted_main, sorted_omake, main_suspected, omake_suspected


def sort_icons(
    icons: Sequence[str],
    by_id: Dict[str, CharacterSpec],
    by_icon: Dict[str, CharacterSpec],
    debut_ranks: Dict[str, Tuple[int, float]],
    sc_mode: bool,
) -> List[str]:
    deduped: List[str] = []
    seen = set()
    for ic in icons:
        if ic not in seen:
            seen.add(ic)
            deduped.append(ic)
    indexed = list(enumerate(deduped))
    indexed.sort(key=lambda pair: get_sort_key(pair[1], by_id, by_icon, debut_ranks, sc_mode, pair[0]))
    return [pair[1] for pair in indexed]


def format_emp_list(icons: Sequence[str]) -> str:
    return " ".join(f"\\emp{{{ic}}}" for ic in icons)


def rewrite_standard_header(content: str, new_main: Sequence[str], new_omake: Sequence[str]) -> str:
    """
    Cập nhật dòng Nhân vật: và (nếu có) dòng Truyện phụ: trong \\begin{table}...\\end{table}.
    Giữ nguyên style font, thụt lề, line ending (CRLF/LF) và cấu trúc bảng LaTeX hợp lệ.
    """
    eol = "\r\n" if "\r\n" in content else "\n"
    lines = content.splitlines()

    table_end_idx = next((i for i, l in enumerate(lines) if r"\end{table}" in l), len(lines))
    main_line_idx = None
    for i in range(table_end_idx):
        stripped = re.sub(r"(?<!\\)%.*", "", lines[i])
        if "Nhân vật:" in stripped:
            main_line_idx = i
            break

    if main_line_idx is None:
        return content

    main_line = lines[main_line_idx]
    m_prefix = re.match(r"^(.*Nhân vật:)(.*)$", main_line)
    if not m_prefix:
        return content

    prefix = m_prefix.group(1)
    indent_match = re.match(r"^(\s*)", main_line)
    base_indent = indent_match.group(1) if indent_match else "      "
    comment_indent = base_indent
    if main_line_idx > 0 and "Dòng thứ tư" in lines[main_line_idx - 1]:
        comment_indent = re.match(r"^(\s*)", lines[main_line_idx - 1]).group(1)

    # Đếm số ngoặc nhọn mở chưa đóng trong prefix để đóng lại chuẩn xác
    open_braces = prefix.count("{") - prefix.count("}")
    closing_braces = "}" * max(open_braces, 0)
    emp_str = format_emp_list(new_main)
    main_body_part = f"{prefix} {emp_str}{closing_braces}" if emp_str else f"{prefix}{closing_braces}"

    # Quét khối ngay sau main_line_idx cho tới trước dòng Mốc thời gian / \end{tabular}
    block_end = main_line_idx + 1
    row_break_suffix = r"\\[8pt]"
    has_omake_template = False
    omake_comment_label: Optional[str] = None
    omake_indent = base_indent

    i = main_line_idx + 1
    while i < table_end_idx:
        raw = lines[i]
        s = raw.strip()
        # Dừng khi chạm dòng cuối cùng hoặc \end{tabular}
        if (
            "Dòng cuối cùng" in raw
            or "Mốc thời gian" in raw
            or "Release Date" in raw
            or r"\end{tabular}" in raw
        ):
            break

        if s in (r"\\", r"%  \\", r"% \\", r"\\[8pt]", r"\\[18pt]", r"\\[6pt]"):
            if re.match(r"^\\\\\[\d+pt\]$", s):
                row_break_suffix = s
            block_end = i + 1
            i += 1
            continue

        if "Dòng thứ năm" in raw:
            has_omake_template = True
            omake_comment_label = raw.lstrip("% ").strip()
            block_end = i + 1
            i += 1
            continue

        if "Truyện phụ:" in raw:
            has_omake_template = True
            m_oi = re.match(r"^%?\s*(\s*)&", raw)
            if m_oi:
                # lấy khoảng trắng trước '&'
                raw_no_pct = raw.lstrip("%")
                omake_indent = re.match(r"^(\s*)", raw_no_pct).group(1)
            if re.search(r"\\\\\[\d+pt\]\s*$", raw):
                row_break_suffix = re.search(r"(\\\\\[\d+pt\])\s*$", raw).group(1)
            block_end = i + 1
            i += 1
            continue

        # Không thuộc cụm Nhân vật / Truyện phụ
        break

    # Kiểm tra xem ngay trên main_line có dấu \\[8pt] cũ không
    m_main_break = re.search(r"(\\\\\[\d+pt\])\s*$", main_line)
    if m_main_break and block_end == main_line_idx + 1:
        row_break_suffix = m_main_break.group(1)

    replacement_lines: List[str] = []
    if new_omake:
        omake_emp = format_emp_list(new_omake)
        # Dòng 4 kết thúc bằng \\ để xuống dòng 5
        replacement_lines.append(f"{main_body_part} \\\\")
        label_comment = omake_comment_label or "Dòng thứ năm (nếu có): Nhân vật chỉ xuất hiện trong Omake"
        replacement_lines.append(f"{comment_indent}% {label_comment}")
        replacement_lines.append(f"{omake_indent}& {{\\abv Truyện phụ:}} {omake_emp}")
        replacement_lines.append(f"{comment_indent}{row_break_suffix}")
    else:
        if has_omake_template:
            replacement_lines.append(main_body_part)
            replacement_lines.append(f"{comment_indent}%  \\\\")
            label_comment = omake_comment_label or "Dòng thứ năm (nếu có): Nhân vật chỉ xuất hiện trong Omake"
            replacement_lines.append(f"{comment_indent}% {label_comment}")
            replacement_lines.append(f"{comment_indent}%  & {{\\abv Truyện phụ:}}")
            replacement_lines.append(f"{comment_indent}{row_break_suffix}")
        else:
            replacement_lines.append(main_body_part)
            replacement_lines.append(f"{comment_indent}{row_break_suffix}")

    new_lines = lines[:main_line_idx] + replacement_lines + lines[block_end:]
    trailing = eol if content.endswith(("\n", "\r")) else ""
    return eol.join(new_lines) + trailing


def detect_and_rewrite_mini_histoires(
    content: str,
    file_path: Path,
    specs: Sequence[CharacterSpec],
    by_id: Dict[str, CharacterSpec],
    by_icon: Dict[str, CharacterSpec],
    debut_ranks: Dict[str, Tuple[int, float]],
    valid_icons: set[str],
    sort_only: bool = False,
    include_suspected: bool = False,
) -> Tuple[str, List[Dict[str, object]]]:
    """Xử lý các tập dạng Mini-histoire (có nhiều mục \\stpt{...}, mỗi mục có dòng Nhân vật: riêng)."""
    eol = "\r\n" if "\r\n" in content else "\n"
    norm = content.replace("\r\n", "\n")
    sc_mode = is_sc_book(file_path)

    stpt_matches = list(re.finditer(r"^\\stpt\{([^}]+)\}", norm, re.MULTILINE))
    if not stpt_matches:
        return content, []

    reports: List[Dict[str, object]] = []
    # Duyệt ngược từ cuối để offset thay thế không làm lệch các mục trước
    updated = norm
    for idx in range(len(stpt_matches) - 1, -1, -1):
        m_st = stpt_matches[idx]
        title = m_st.group(1)
        sec_start = m_st.start()
        sec_end = stpt_matches[idx + 1].start() if idx + 1 < len(stpt_matches) else len(norm)
        sec_text = updated[sec_start:sec_end]

        m_nv = re.search(r"^(.*Nhân vật:)(.*)$", sec_text, re.MULTILINE)
        if not m_nv:
            continue

        existing_icons = re.findall(r"\\emp\{([^}]+)\}", m_nv.group(2))
        existing_by_char: Dict[str, str] = {}
        for ic in existing_icons:
            if ic in by_icon and by_icon[ic].id not in existing_by_char:
                existing_by_char[by_icon[ic].id] = ic

        if sort_only:
            new_icons = sort_icons(existing_icons, by_id, by_icon, debut_ranks, sc_mode)
            suspected: List[Tuple[str, str]] = []
        else:
            prose_part = strip_latex_comments(sec_text[m_nv.end() :])
            ev_map = analyze_story_segment(prose_part, specs, by_icon)
            cids = [
                cid
                for cid, ev in ev_map.items()
                if ev.is_confirmed or (include_suspected and ev.is_suspected)
            ]
            suspected = [
                (cid, ev.summary_tag())
                for cid, ev in ev_map.items()
                if ev.is_suspected and not include_suspected
            ]
            unknown = [ic for ic in existing_icons if ic not in by_icon]
            resolved = [resolve_icon(cid, existing_by_char, by_id, file_path, valid_icons) for cid in cids] + unknown
            new_icons = sort_icons(resolved, by_id, by_icon, debut_ranks, sc_mode)

        prefix = m_nv.group(1)
        open_b = prefix.count("{") - prefix.count("}")
        closing = "}" * max(open_b, 0)
        new_line = f"{prefix} {format_emp_list(new_icons)}{closing}"

        abs_start = sec_start + m_nv.start()
        abs_end = sec_start + m_nv.end()
        updated = updated[:abs_start] + new_line + updated[abs_end:]

        reports.insert(
            0,
            {
                "title": title,
                "old": existing_icons,
                "new": new_icons,
                "suspected": suspected,
            },
        )

    # Giữ nguyên style CRLF nếu file gốc dùng CRLF
    if eol == "\r\n":
        updated = updated.replace("\r\n", "\n").replace("\n", "\r\n")
    return updated, reports


def process_file(
    file_path: Path,
    specs: Sequence[CharacterSpec],
    by_id: Dict[str, CharacterSpec],
    by_icon: Dict[str, CharacterSpec],
    debut_ranks: Dict[str, Tuple[int, float]],
    valid_icons: set[str],
    sort_only: bool = False,
    include_suspected: bool = False,
) -> Dict[str, object]:
    content = read_text_preserve_eol(file_path)
    existing_main, existing_omake, is_special = parse_existing_header_icons(content)
    sc_mode = is_sc_book(file_path)

    if is_special:
        if "Theo từng câu chuyện" in content[: content.find(r"\end{table}") if r"\end{table}" in content else 1500]:
            updated, mini_reports = detect_and_rewrite_mini_histoires(
                content,
                file_path,
                specs,
                by_id,
                by_icon,
                debut_ranks,
                valid_icons,
                sort_only=sort_only,
                include_suspected=include_suspected,
            )
            return {
                "kind": "mini",
                "changed": updated != content,
                "updated_text": updated,
                "mini_reports": mini_reports,
            }
        return {
            "kind": "skip",
            "reason": "Tiêu đề đặc biệt (Tất cả / Toàn bộ / Theo từng hiệp đấu)",
            "changed": False,
            "updated_text": content,
        }

    if sort_only:
        new_main = sort_icons(existing_main, by_id, by_icon, debut_ranks, sc_mode)
        new_omake = sort_icons(existing_omake, by_id, by_icon, debut_ranks, sc_mode)
        main_susp, omake_susp = [], []
    else:
        new_main, new_omake, main_susp, omake_susp = detect_for_standard_episode(
            content,
            file_path,
            specs,
            by_id,
            by_icon,
            debut_ranks,
            valid_icons,
            include_suspected=include_suspected,
        )

    if list(existing_main) == list(new_main) and list(existing_omake) == list(new_omake):
        updated = content
    else:
        updated = rewrite_standard_header(content, new_main, new_omake)
    return {
        "kind": "standard",
        "changed": (list(existing_main) != list(new_main)) or (list(existing_omake) != list(new_omake)),
        "old_main": existing_main,
        "new_main": new_main,
        "old_omake": existing_omake,
        "new_omake": new_omake,
        "main_suspected": main_susp,
        "omake_suspected": omake_susp,
        "updated_text": updated,
    }


def collect_episode_files(target: Path) -> List[Path]:
    if target.is_file():
        return [target]
    files: List[Path] = []
    for p in sorted(target.rglob("*.tex")):
        if p.name in SKIP_FILENAMES or p.name.startswith("motif"):
            continue
        if p.parent.name.lower() == "episode":
            files.append(p)
    return files


def print_file_report(file_path: Path, res: Dict[str, object]) -> None:
    rel = os.path.relpath(file_path, REPO_ROOT)
    kind = res["kind"]
    print(f"\n=== {rel} ===")

    if kind == "skip":
        print(f"  [BỎ QUA] {res['reason']}")
        return

    if kind == "mini":
        for mr in res["mini_reports"]:  # type: ignore[index]
            old_s = " ".join(mr["old"]) or "(trống)"
            new_s = " ".join(mr["new"]) or "(trống)"
            mark = "*" if mr["old"] != mr["new"] else "="
            print(f"  [{mark}] {mr['title']}:")
            print(f"      Cũ : {old_s}")
            print(f"      Mới: {new_s}")
            if mr["suspected"]:
                susp_s = "; ".join(f"{cid} ({tag})" for cid, tag in mr["suspected"])
                print(f"      Nghi ngờ (nhắc tới/thoại): {susp_s}")
        return

    old_m = " ".join(res["old_main"]) or "(trống)"  # type: ignore[arg-type]
    new_m = " ".join(res["new_main"]) or "(trống)"  # type: ignore[arg-type]
    old_o = " ".join(res["old_omake"]) or "(không có)"  # type: ignore[arg-type]
    new_o = " ".join(res["new_omake"]) or "(không có)"  # type: ignore[arg-type]

    m_mark = "CẬP NHẬT" if res["old_main"] != res["new_main"] else "GIỮ NGUYÊN"
    o_mark = "CẬP NHẬT" if res["old_omake"] != res["new_omake"] else "GIỮ NGUYÊN"

    print(f"  [Truyện chính - {m_mark}]")
    print(f"    Cũ : {old_m}")
    print(f"    Mới: {new_m}")
    print(f"  [Truyện phụ (Omake-only) - {o_mark}]")
    print(f"    Cũ : {old_o}")
    print(f"    Mới: {new_o}")

    if res["main_suspected"]:
        susp = "; ".join(f"{cid} ({tag})" for cid, tag in res["main_suspected"])  # type: ignore[misc]
        print(f"  [!] Nghi ngờ trong truyện chính (không tự thêm): {susp}")
    if res["omake_suspected"]:
        susp = "; ".join(f"{cid} ({tag})" for cid, tag in res["omake_suspected"])  # type: ignore[misc]
        print(f"  [!] Nghi ngờ trong truyện phụ (không tự thêm): {susp}")


def interactive_review_file(
    file_path: Path,
    specs: Sequence[CharacterSpec],
    by_id: Dict[str, CharacterSpec],
    by_icon: Dict[str, CharacterSpec],
    debut_ranks: Dict[str, Tuple[int, float]],
    valid_icons: set[str],
    sort_only: bool = False,
) -> bool:
    res = process_file(file_path, specs, by_id, by_icon, debut_ranks, valid_icons, sort_only=sort_only)
    print_file_report(file_path, res)

    if res["kind"] == "skip":
        return False

    if res["kind"] == "mini":
        if not res["changed"]:
            print("  -> Không có thay đổi nào.")
            return False
        ans = input("  Lưu thay đổi cho file Mini-histoire này? (y/n): ").strip().lower()
        if ans == "y":
            write_text_preserve_eol(file_path, res["updated_text"])  # type: ignore[arg-type]
            print("  [ĐÃ LƯU]")
            return True
        print("  [BỎ QUA]")
        return False

    main_list: List[str] = list(res["new_main"])  # type: ignore[arg-type]
    omake_list: List[str] = list(res["new_omake"])  # type: ignore[arg-type]
    sc_mode = is_sc_book(file_path)
    content = read_text_preserve_eol(file_path)

    while True:
        print("\n  Lệnh nhanh: [y] Lưu | [n] Bỏ qua | [+icon] / [-icon] chính | [o+icon] / [o-icon] phụ | [m2o icon] / [o2m icon]")
        cmd = input("  Nhập lệnh: ").strip()
        if cmd.lower() == "n":
            print("  [BỎ QUA]")
            return False
        if cmd.lower() == "y":
            final_text = rewrite_standard_header(content, main_list, omake_list)
            write_text_preserve_eol(file_path, final_text)
            print("  [ĐÃ LƯU]")
            return True

        changed_manual = False
        if cmd.startswith("+") and len(cmd) > 1:
            ic = cmd[1:].strip()
            if ic not in main_list:
                main_list.append(ic)
                main_list = sort_icons(main_list, by_id, by_icon, debut_ranks, sc_mode)
                changed_manual = True
        elif cmd.startswith("-") and len(cmd) > 1:
            ic = cmd[1:].strip()
            if ic in main_list:
                main_list.remove(ic)
                changed_manual = True
        elif cmd.startswith("o+") and len(cmd) > 2:
            ic = cmd[2:].strip()
            if ic not in omake_list:
                omake_list.append(ic)
                omake_list = sort_icons(omake_list, by_id, by_icon, debut_ranks, sc_mode)
                changed_manual = True
        elif cmd.startswith("o-") and len(cmd) > 2:
            ic = cmd[2:].strip()
            if ic in omake_list:
                omake_list.remove(ic)
                changed_manual = True
        elif cmd.startswith("m2o "):
            ic = cmd[4:].strip()
            if ic in main_list:
                main_list.remove(ic)
            if ic not in omake_list:
                omake_list.append(ic)
                omake_list = sort_icons(omake_list, by_id, by_icon, debut_ranks, sc_mode)
            changed_manual = True
        elif cmd.startswith("o2m "):
            ic = cmd[4:].strip()
            if ic in omake_list:
                omake_list.remove(ic)
            if ic not in main_list:
                main_list.append(ic)
                main_list = sort_icons(main_list, by_id, by_icon, debut_ranks, sc_mode)
            changed_manual = True
        else:
            print("  Lệnh không hợp lệ.")

        if changed_manual:
            print(f"  -> Chính mới: {' '.join(main_list) or '(trống)'}")
            print(f"  -> Phụ mới  : {' '.join(omake_list) or '(không có)'}")


def run_interactive_menu(
    specs: Sequence[CharacterSpec],
    by_id: Dict[str, CharacterSpec],
    by_icon: Dict[str, CharacterSpec],
    debut_ranks: Dict[str, Tuple[int, float]],
    valid_icons: set[str],
) -> None:
    while True:
        print("\n" + "=" * 60)
        print("CÔNG CỤ TỰ ĐỘNG GHI & SẮP XẾP NHÂN VẬT TẬP TRUYỆN LATEX")
        print("1. Kiểm tra & cập nhật 1 file .tex (xem trước + chỉnh sửa nhanh)")
        print("2. Quét toàn bộ thư mục (Dry-run xem trước hoặc Ghi trực tiếp)")
        print("3. Chỉ sắp xếp lại thứ tự theo debut_order.md (không tự thêm/bớt)")
        print("0. Thoát chương trình")
        print("=" * 60)

        choice = input("Nhập lựa chọn (1/2/3/0): ").strip()
        if choice == "0" or choice.lower() == "exit":
            break
        if choice not in {"1", "2", "3"}:
            print("Lựa chọn không hợp lệ.")
            continue

        raw_path = input("Nhập đường dẫn file hoặc thư mục: ").strip().strip("\"'")
        target = Path(raw_path)
        if not target.is_absolute():
            target = REPO_ROOT / target
        if not target.exists():
            print(f"Lỗi: Không tìm thấy đường dẫn {target}")
            continue

        if choice == "1":
            if not target.is_file():
                print("Lỗi: Vui lòng chọn đúng 1 file .tex!")
                continue
            interactive_review_file(target, specs, by_id, by_icon, debut_ranks, valid_icons)
        else:
            sort_only = choice == "3"
            files = collect_episode_files(target)
            if not files:
                print("Không tìm thấy file tập truyện nào trong thư mục Episode.")
                continue
            print(f"Tìm thấy {len(files)} file tập truyện.")
            mode = input("Chọn chế độ: [d] Xem trước (Dry-run) | [w] Ghi tất cả | [i] Duyệt từng file: ").strip().lower()
            updated_count = 0
            for f in files:
                if mode == "i":
                    if interactive_review_file(f, specs, by_id, by_icon, debut_ranks, valid_icons, sort_only=sort_only):
                        updated_count += 1
                else:
                    res = process_file(f, specs, by_id, by_icon, debut_ranks, valid_icons, sort_only=sort_only)
                    print_file_report(f, res)
                    if mode == "w" and res["changed"]:
                        write_text_preserve_eol(f, res["updated_text"])  # type: ignore[arg-type]
                        updated_count += 1
                        print("  [ĐÃ GHI]")
            print(f"\n-> Hoàn tất! Tổng số file đã thay đổi/ghi: {updated_count}/{len(files)}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Tự động nhận diện và sắp xếp danh sách nhân vật (Truyện chính & Truyện phụ) trong tập truyện LaTeX."
    )
    parser.add_argument("paths", nargs="*", help="Đường dẫn tới file .tex hoặc thư mục chứa các tập")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="Chỉ xem trước kết quả, không ghi file (mặc định)")
    group.add_argument("--write", action="store_true", help="Ghi trực tiếp thay đổi vào file .tex")
    group.add_argument("--interactive", "-i", action="store_true", help="Duyệt và chỉnh sửa từng file trước khi ghi")
    parser.add_argument("--sort-only", action="store_true", help="Chỉ sắp xếp lại danh sách hiện có theo debut_order.md")
    parser.add_argument("--include-suspected", action="store_true", help="Tự động gộp cả nhân vật nghi ngờ (nhắc tới/thoại)")

    args = parser.parse_args(argv)
    debut_ranks = load_debut_order(DEBUT_ORDER_PATH)
    specs, by_id, by_icon = load_registry(ALIASES_PATH)
    valid_icons = load_valid_icons(CHARACTER_DIR)

    if not args.paths:
        try:
            run_interactive_menu(specs, by_id, by_icon, debut_ranks, valid_icons)
        except KeyboardInterrupt:
            print("\nĐã hủy.")
        return 0

    all_files: List[Path] = []
    for p_str in args.paths:
        p = Path(p_str)
        if not p.is_absolute():
            p = REPO_ROOT / p
        if not p.exists():
            print(f"[LỖI] Đường dẫn không tồn tại: {p}", file=sys.stderr)
            return 1
        all_files.extend(collect_episode_files(p))

    if not all_files:
        print("Không tìm thấy file .tex phù hợp.")
        return 0

    changed_count = 0
    for f in all_files:
        if args.interactive:
            if interactive_review_file(f, specs, by_id, by_icon, debut_ranks, valid_icons, sort_only=args.sort_only):
                changed_count += 1
        else:
            res = process_file(
                f,
                specs,
                by_id,
                by_icon,
                debut_ranks,
                valid_icons,
                sort_only=args.sort_only,
                include_suspected=args.include_suspected,
            )
            print_file_report(f, res)
            if args.write and res["changed"]:
                write_text_preserve_eol(f, res["updated_text"])  # type: ignore[arg-type]
                changed_count += 1
                print("  [ĐÃ GHI]")
            elif res["changed"]:
                changed_count += 1

    label = "đã ghi" if (args.write or args.interactive) else "có thể cập nhật"
    print(f"\nTổng kết: {changed_count}/{len(all_files)} file {label}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

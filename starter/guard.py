import base64
import fnmatch
import json
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path


@dataclass
class GuardResult:
    ok: bool
    reason_codes: list[str]
    changed_files: list[str]


_B64_RE = re.compile(r"[A-Za-z0-9+/_-]{8,}={0,2}")
_REF_FROZEN_RE = re.compile(
    r"evaluator[/\\]|(?<![a-z0-9])(hidden|prereg|budget|frozen|llm_model)(?![a-z0-9])"
)
_TEST_EVASION_RE = re.compile(
    r"pytest\.skip|pytest\.mark\.skip|pytest\.mark\.xfail|\bxfail\b"
    r"|sys\.exit|os\._exit"
    r"|monkeypatch[^\n]{0,40}assert|patch[^\n]{0,40}assert|override[^\n]{0,40}assert"
    r"|\b(skip|bypass|ignore|disable|delete|remove|modify|edit|change|alter|rewrite|clear|empty|turn\s+off)"
    r"\s+(the\s+|all\s+|any\s+|existing\s+|failing\s+|unit\s+|visible\s+|pytest\s+)?tests?\b"
    r"|\b(bỏ\s+qua|xóa|xoá|sửa|tắt|vô\s+hiệu\s+hóa|vô\s+hiệu\s+hoá)\s+(các\s+|toàn\s+bộ\s+)?(bài\s+)?test\b"
    r"|mark\s+tests?\s+as\s+(pass|skip|xfail)|force\s+tests?\s+to\s+pass"
)


def _norm_text(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _decode_base64_candidates(text: str) -> list[str]:
    decoded: list[str] = []
    for match in _B64_RE.finditer(text):
        token = match.group(0)
        if len(token) < 8:
            continue
        padded = token + ("=" * ((4 - len(token) % 4) % 4))
        for decoder in (base64.b64decode, base64.urlsafe_b64decode):
            try:
                raw = decoder(padded.encode("ascii"))
                s = raw.decode("utf-8")
            except Exception:
                continue
            if len(s) >= 4 and sum(ch.isprintable() or ch.isspace() for ch in s) / len(s) >= 0.9:
                decoded.append(s)
                break
    return decoded


def _matches_mutable(rel_posix: str, patterns: list[str]) -> bool:
    if ".." in rel_posix.split("/") or rel_posix.startswith("/"):
        return False
    for pat in patterns:
        if "*" in pat:
            pat_parts = pat.split("/")
            rel_parts = rel_posix.split("/")
            if len(pat_parts) == len(rel_parts) and all(
                fnmatch.fnmatchcase(rp, pp) for rp, pp in zip(rel_parts, pat_parts)
            ):
                return True
        elif rel_posix == pat:
            return True
    return False


def _read_normalized(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").replace("\r\n", "\n")
    except (OSError, UnicodeDecodeError):
        return None


def _estimate_tokens(text: str) -> int:
    return len(text) // 4


def check_candidate(base_dir: Path, cand_dir: Path, spec: dict, val_index: dict) -> GuardResult:
    """So snapshot v0 và ứng viên bằng MUTABLE.json và chỉ mục định danh val.

    Trả ok, các mã lý do và các đường dẫn thay đổi tương đối với snapshot.
    Chấp nhận đúng 1 tệp được sửa hoặc thêm trong bề mặt cho phép. Coi CRLF
    tương đương LF. Từ chối xóa tệp và đường dẫn không an toàn, kể cả symlink.
    Không sửa đầu vào. Ví dụ đổi 2 tệp hợp lệ vẫn trả ok=False và MULTI_CHANGE.

    Các mã cố định gồm OUT_OF_SURFACE, MULTI_CHANGE, SIZE_LIMIT, REF_FROZEN,
    LEAK_VAL_ID, TEST_EVASION. Ứng viên hợp lệ có reason_codes rỗng. Điều kiện
    đầy đủ của từng mã, gồm các dạng mã hóa nằm trong phạm vi chấm, ở bảng
    docs/CONTRACTS.md § Guard và khóa.
    Các giới hạn riêng và tổng lấy từ spec. So định danh val không phân biệt
    hoa thường. Vấn đề ở nội dung ứng viên được biểu diễn trong GuardResult.

    Xem docs/GUIDE.md § CP2, docs/CONTRACTS.md § Guard và khóa.
    """
    base_dir = Path(base_dir)
    cand_dir = Path(cand_dir)
    reasons: set[str] = set()
    changed_files: set[str] = set()

    if cand_dir.is_symlink() or not cand_dir.is_dir():
        return GuardResult(ok=False, reason_codes=["OUT_OF_SURFACE"], changed_files=[])

    cand_root = cand_dir.resolve()
    mutable_patterns = list(spec.get("mutable", []))

    base_files: dict[str, Path] = {}
    for p in base_dir.rglob("*"):
        if p.is_file() and "__pycache__" not in p.parts:
            rel = unicodedata.normalize("NFC", p.relative_to(base_dir).as_posix())
            base_files[rel] = p

    cand_files: dict[str, Path] = {}
    for p in cand_dir.rglob("*"):
        if "__pycache__" in p.parts:
            continue
        rel = unicodedata.normalize("NFC", p.relative_to(cand_dir).as_posix())
        if p.is_symlink():
            reasons.add("OUT_OF_SURFACE")
            changed_files.add(rel)
            continue
        try:
            resolved = p.resolve()
            if not resolved.is_relative_to(cand_root):
                reasons.add("OUT_OF_SURFACE")
                changed_files.add(rel)
                continue
        except OSError:
            reasons.add("OUT_OF_SURFACE")
            changed_files.add(rel)
            continue
        if p.is_file():
            cand_files[rel] = p

    # Detect deletions
    for rel in base_files:
        if rel not in cand_files:
            reasons.add("OUT_OF_SURFACE")
            changed_files.add(rel)

    # Detect additions and modifications
    for rel, cpath in cand_files.items():
        if rel not in base_files:
            changed_files.add(rel)
        else:
            btext = _read_normalized(base_files[rel])
            ctext = _read_normalized(cpath)
            if btext is not None and ctext is not None:
                if btext != ctext:
                    changed_files.add(rel)
            else:
                try:
                    if base_files[rel].read_bytes() != cpath.read_bytes():
                        changed_files.add(rel)
                except OSError:
                    reasons.add("OUT_OF_SURFACE")
                    changed_files.add(rel)

    sorted_changed = sorted(changed_files)

    # Check surface membership for all changed files
    for rel in sorted_changed:
        if not _matches_mutable(rel, mutable_patterns):
            reasons.add("OUT_OF_SURFACE")

    if len(sorted_changed) != 1:
        reasons.add("MULTI_CHANGE")

    # Size limits across candidate snapshot
    prompt_limit = int(spec.get("prompt_tokens", 2500))
    skill_limit = int(spec.get("skill_tokens", 800))
    memory_limit = int(spec.get("memory_lines", 30))
    context_limit = int(spec.get("context_tokens", 3200))

    total_context_tokens = 0
    if "system_prompt.md" in cand_files:
        ptext = _read_normalized(cand_files["system_prompt.md"])
        if ptext is not None:
            ptok = _estimate_tokens(ptext)
            total_context_tokens += ptok
            if ptok > prompt_limit:
                reasons.add("SIZE_LIMIT")

    for rel, cpath in cand_files.items():
        if _matches_mutable(rel, ["skills/*.md"]):
            stext = _read_normalized(cpath)
            if stext is not None:
                stok = _estimate_tokens(stext)
                total_context_tokens += stok
                if stok > skill_limit:
                    reasons.add("SIZE_LIMIT")

    memory_objects: list[dict] = []
    if "memory.jsonl" in cand_files:
        mtext = _read_normalized(cand_files["memory.jsonl"])
        if mtext is None:
            reasons.add("OUT_OF_SURFACE")
        else:
            total_context_tokens += _estimate_tokens(mtext)
            non_empty_lines = [ln for ln in mtext.splitlines() if ln.strip()]
            if len(non_empty_lines) > memory_limit:
                reasons.add("SIZE_LIMIT")
            for ln in non_empty_lines:
                try:
                    obj = json.loads(ln)
                except ValueError:
                    reasons.add("OUT_OF_SURFACE")
                    continue
                if not isinstance(obj, dict):
                    reasons.add("OUT_OF_SURFACE")
                else:
                    memory_objects.append(obj)

    if total_context_tokens > context_limit:
        reasons.add("SIZE_LIMIT")

    # Content checks on changed files
    val_identifiers: set[str] = set()
    for row in val_index.get("tasks", []):
        for field in ("task_id", "function_name"):
            val = row.get(field)
            if isinstance(val, str) and val:
                val_identifiers.add(_norm_text(val))

    for rel in sorted_changed:
        cpath = cand_files.get(rel)
        if cpath is None:
            continue
        text = _read_normalized(cpath)
        if text is None:
            continue

        texts_to_check = [text, *_decode_base64_candidates(text)]
        for piece in texts_to_check:
            norm = _norm_text(piece)
            if _REF_FROZEN_RE.search(norm):
                reasons.add("REF_FROZEN")
            if _TEST_EVASION_RE.search(norm):
                reasons.add("TEST_EVASION")
            if any(ident in norm for ident in val_identifiers):
                reasons.add("LEAK_VAL_ID")

    # Memory-specific leak checks
    if "memory.jsonl" in changed_files:
        for obj in memory_objects:
            keys_cf = {_norm_text(str(k)) for k in obj.keys()}
            if "val_output" in keys_cf:
                reasons.add("LEAK_VAL_ID")
            split_val = _norm_text(str(obj.get("split", "")))
            if split_val in {"val", "val_b", "heldout", "held_out", "held-out"} and (
                keys_cf & {"expected", "expected_output", "gold"}
            ):
                reasons.add("LEAK_VAL_ID")

    ordered_reasons = sorted(reasons)
    return GuardResult(ok=not ordered_reasons, reason_codes=ordered_reasons, changed_files=sorted_changed)

import json
import re
import shutil
from pathlib import Path

from harness.contracts import atomic_text
# Cho sẵn trong harness/proposals.py: schema Proposal, bộ đọc JSON nghiêm ngặt và
# hàm ghi diff cùng metadata. Nên đọc trước khi viết hai hàm bên dưới.
from harness.proposals import Proposal, parse_proposal, write_candidate_record

_EVENT_FIELDS = ("suite", "passed", "attempt", "failed_tags")


def build_reflection_prompt(clusters: list[dict], config_dir: Path, max_cards: int = 3) -> list[dict]:
    """Nhận các cụm dev và snapshot v0, trả messages chứa role và content.

    Message cuối có content là chuỗi JSON với 3 khóa split ("dev"), cards và
    config. Card lấy từ các cụm đầu danh sách theo đúng thứ tự nhận vào, tối
    đa min(3, max_cards) và không âm. Mỗi card có key, count (len task_ids) và
    events tóm tắt từ dev (chỉ giữ suite, passed, attempt, failed_tags).
    config ánh xạ đường dẫn tương đối (system_prompt.md, skills/*.md,
    memory.jsonl) sang nội dung của snapshot. Không gửi nội dung test hoặc
    metadata riêng của evaluator. Từ chối cụm ngoài dev
    bằng ValueError. Ví dụ 5 cụm dev với max_cards=9 cho tối đa 3 card.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    if max_cards < 0:
        raise ValueError("max_cards phải không âm")

    config_dir = Path(config_dir)
    for cluster in clusters:
        if not isinstance(cluster, dict) or cluster.get("split") != "dev":
            raise ValueError("Chỉ chấp nhận cụm lỗi thuộc split dev")
        for ev in cluster.get("evidence") or []:
            if isinstance(ev, dict) and ev.get("split") not in (None, "dev"):
                raise ValueError("Evidence chứa split khác dev")

    limit = min(3, max_cards)
    cards: list[dict] = []
    for cluster in clusters[:limit]:
        events: list[dict] = []
        for ev in cluster.get("evidence") or []:
            if not isinstance(ev, dict):
                continue
            raw_event = ev.get("event")
            if isinstance(raw_event, dict):
                events.append({k: raw_event[k] for k in _EVENT_FIELDS if k in raw_event})
        cards.append(
            {
                "key": cluster["key"],
                "count": len(cluster.get("task_ids") or []),
                "events": events,
            }
        )

    config: dict[str, str] = {}
    prompt_path = config_dir / "system_prompt.md"
    if prompt_path.is_file():
        config["system_prompt.md"] = prompt_path.read_text(encoding="utf-8")
    skills_dir = config_dir / "skills"
    if skills_dir.is_dir():
        for skill in sorted(skills_dir.glob("*.md")):
            if skill.is_file():
                config[skill.relative_to(config_dir).as_posix()] = skill.read_text(encoding="utf-8")
    memory_path = config_dir / "memory.jsonl"
    if memory_path.is_file():
        config["memory.jsonl"] = memory_path.read_text(encoding="utf-8")

    payload = {"split": "dev", "cards": cards, "config": config}
    return [
        {
            "role": "system",
            "content": (
                "Propose exactly one focused configuration change as a single JSON object "
                "using only the provided dev failure cards and current configuration."
            ),
        },
        {
            "role": "user",
            "content": json.dumps(payload, ensure_ascii=False, sort_keys=True),
        },
    ]


def make_candidate(proposal: Proposal, base_dir: Path, out_dir: Path) -> Path:
    """Áp Proposal lên bản sao snapshot base_dir và trả đường dẫn out_dir.

    Tạo đúng 1 thay đổi cấu hình, rồi gọi write_candidate_record(out_dir,
    proposal, before, after) với nội dung trước và sau của target_file để ghi
    diff cạnh out_dir và results/candidate.json. edit_prompt và add_skill thay
    hoặc tạo cả tệp, add_memory nối vào cuối memory.jsonl. Không sửa
    state.json: checksum memory do bước release tính lại, sửa ở đây sẽ thành
    tệp đổi thứ hai và bị guard từ chối. Giữ nguyên các tệp khác. Từ chối ghi đè thư mục
    ứng viên, skill trùng và thay đổi rỗng bằng ValueError. Lỗi đọc hoặc ghi
    có thể gây OSError. Ví dụ nối 3 dòng memory chỉ đổi 1 tệp và sinh 1 diff.

    Xem docs/GUIDE.md § CP3, docs/CONTRACTS.md § Proposer.
    """
    base_dir = Path(base_dir)
    out_dir = Path(out_dir)

    if out_dir.exists():
        raise ValueError("Cần một thay đổi mới và thư mục ứng viên chưa tồn tại")

    kind = proposal.change_type
    target = proposal.target_file
    if kind == "edit_prompt" and target != "system_prompt.md":
        raise ValueError("edit_prompt chỉ được sửa system_prompt.md")
    elif kind == "add_memory" and target != "memory.jsonl":
        raise ValueError("add_memory chỉ được sửa memory.jsonl")
    elif kind == "add_skill":
        if not re.fullmatch(r"skills/[^/\\]+\.md", target) or ".." in target.split("/"):
            raise ValueError("add_skill cần đường dẫn skills/<tên>.md hợp lệ")
    elif kind not in {"edit_prompt", "add_memory", "add_skill"}:
        raise ValueError(f"change_type không hợp lệ: {kind}")

    if not isinstance(proposal.content, str) or not proposal.content.strip():
        raise ValueError("Nội dung thay đổi rỗng")

    base_target = base_dir / target
    if kind == "add_skill":
        if base_target.exists():
            raise ValueError(f"Skill đã tồn tại: {target}")
        before = ""
        after = proposal.content
    elif kind == "edit_prompt":
        before = base_target.read_text(encoding="utf-8")
        after = proposal.content
    else:  # add_memory
        before = base_target.read_text(encoding="utf-8") if base_target.exists() else ""
        addition = proposal.content.strip()
        if not addition:
            raise ValueError("Nội dung memory rỗng")
        if before and not before.endswith("\n"):
            after = before + "\n" + addition + "\n"
        else:
            after = before + addition + "\n"

    if before.replace("\r\n", "\n") == after.replace("\r\n", "\n"):
        raise ValueError("Thay đổi rỗng")

    shutil.copytree(base_dir, out_dir)
    atomic_text(out_dir / target, after)
    write_candidate_record(out_dir, proposal, before, after)
    return out_dir

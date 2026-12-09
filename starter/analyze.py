import json
from dataclasses import dataclass
from pathlib import Path


class SplitError(ValueError):
    pass


@dataclass
class Cluster:
    key: str
    task_ids: list[str]
    evidence: list[dict]
    hypothesis: str = ""
    split: str = "dev"


def load_dev_trace(path: str) -> list[dict]:
    """Đọc tệp UTF-8 JSONL tại path, trả danh sách object theo thứ tự tệp.

    Bỏ dòng trắng, tệp rỗng cho danh sách rỗng. Một dòng thiếu split hoặc
    có split khác dev làm hỏng cả lượt đọc và gây SplitError. Tệp thiếu gây
    OSError, JSON lỗi gây ValueError. Ví dụ 2 dòng dev và 1 dòng trắng cho 2 row.

    Xem docs/GUIDE.md § CP1, docs/CONTRACTS.md § Tác vụ và trace.
    """
    text = Path(path).read_text(encoding="utf-8")
    rows: list[dict] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        if not isinstance(item, dict):
            raise ValueError("Mỗi dòng trace phải là JSON object")
        if item.get("split") != "dev":
            raise SplitError(f"Trace chứa split không hợp lệ: {item.get('split')!r}")
        rows.append(item)
    return rows


def cluster_failures(rows: list[dict], min_size: int = 3) -> list[Cluster]:
    """Nhận trace dev và kích thước cụm tối thiểu, trả các Cluster tất định.

    Cụm dùng khóa family:tag đầu tiên, chỉ gồm tác vụ trượt, tính task_id
    duy nhất. Evidence lưu tối thiểu 2 event test_result thật dưới dạng
    {task_id, split, event}. hypothesis ban đầu rỗng. Loại cụm nhỏ hoặc
    thiếu evidence. Từ chối split khác dev bằng SplitError và min_size < 1
    bằng ValueError. Ví dụ 3 tác vụ cùng họ và tag đủ evidence tạo 1 cụm
    với min_size=3, còn 2 tác vụ tạo 0 cụm.

    Xem docs/GUIDE.md § CP1, docs/CONTRACTS.md § Hàm học viên.
    """
    if min_size < 1:
        raise ValueError("min_size phải >= 1")

    for row in rows:
        if not isinstance(row, dict) or row.get("split") != "dev":
            raise SplitError("Chỉ chấp nhận trace thuộc split dev")

    grouped_tasks: dict[str, set[str]] = {}
    grouped_rows: dict[str, list[dict]] = {}

    for row in rows:
        if row.get("passed", False):
            continue
        family = row.get("family")
        failed_tags = row.get("failed_tags") or []
        if not family or not failed_tags:
            continue
        tag = failed_tags[0]
        key = f"{family}:{tag}"
        task_id = row.get("task_id")
        if not task_id:
            continue
        grouped_tasks.setdefault(key, set()).add(task_id)
        grouped_rows.setdefault(key, []).append(row)

    clusters: list[Cluster] = []
    for key, task_set in grouped_tasks.items():
        if len(task_set) < min_size:
            continue
        task_ids = sorted(task_set)
        rows_for_key = sorted(grouped_rows[key], key=lambda r: r["task_id"])

        failing_ev: list[dict] = []
        other_ev: list[dict] = []
        seen_ev: set[tuple[str, str]] = set()
        for row in rows_for_key:
            tid = row["task_id"]
            for event in row.get("events") or []:
                if not isinstance(event, dict) or event.get("type") != "test_result":
                    continue
                sig = (tid, json.dumps(event, sort_keys=True, ensure_ascii=False))
                if sig in seen_ev:
                    continue
                seen_ev.add(sig)
                entry = {"task_id": tid, "split": "dev", "event": event}
                if event.get("passed") is False:
                    failing_ev.append(entry)
                else:
                    other_ev.append(entry)

        evidence = failing_ev if len(failing_ev) >= 2 else (failing_ev + other_ev)
        if len(evidence) < 2:
            continue
        clusters.append(Cluster(key=key, task_ids=task_ids, evidence=evidence, hypothesis="", split="dev"))

    clusters.sort(key=lambda c: (-len(c.task_ids), c.key))
    return clusters

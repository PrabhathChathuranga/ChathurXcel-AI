import csv
import json
import time
from datetime import datetime, timezone
from pathlib import Path
import requests

BASE_URL = "http://localhost:3000"
FLOW_ID = "db6db3f5-d7e0-4aa6-ae61-1d034723485c"
ENDPOINT = f"{BASE_URL}/api/v1/prediction/{FLOW_ID}"

EVAL_DIR = Path(__file__).resolve().parent
QUERIES_FILE = EVAL_DIR / "test_queries.json"
RESULTS_DIR = EVAL_DIR / "results"

REFUSAL_MARKERS = [
    "විෂය නිර්දේශයෙන් පිටත",
    "විෂය නිර්දේශයට අයත් නොවේ",
    "විෂය නිර්දේශයට අදාළ නොවේ",
    "විෂය නිර්දේශයට ඇතුළත් නොවේ",
    "සා.පෙළ ict විෂය නිර්දේශය",
    "ලබා දී ඇති මූලාශ්‍රවල",
    "සඳහන් වී නොමැත",
    "පිළිතුරු දිය නොහැක",
    "සීමා වී ඇත",
    "outside the syllabus",
    "out of syllabus",
    "not in the syllabus",
    "cannot answer",
]


def extract_answer_and_sources(payload: dict) -> tuple[str, list[dict]]:
    text = ""
    if isinstance(payload.get("text"), str):
        text = payload["text"]
    elif isinstance(payload.get("answer"), str):
        text = payload["answer"]
    elif isinstance(payload.get("data"), dict) and isinstance(payload["data"].get("text"), str):
        text = payload["data"]["text"]

    sources = payload.get("sourceDocuments")
    if not isinstance(sources, list) and isinstance(payload.get("data"), dict):
        sources = payload["data"].get("sourceDocuments")
    if not isinstance(sources, list):
        sources = []

    return text.strip(), sources


def is_refusal(answer: str) -> bool:
    lowered = answer.lower()
    return any(marker.lower() in lowered for marker in REFUSAL_MARKERS)


def evaluate_query(item: dict) -> dict:
    session_id = f"eval-{item['id']}-{int(time.time())}"
    body = {
        "question": item["question"],
        "overrideConfig": {"sessionId": session_id},
    }

    start = time.perf_counter()
    status = "OK"
    error_msg = ""
    answer = ""
    sources = []

    try:
        resp = requests.post(ENDPOINT, json=body, timeout=120)
        resp.raise_for_status()
        payload = resp.json()
        if isinstance(payload, dict):
            answer, sources = extract_answer_and_sources(payload)
        else:
            answer = str(payload)
    except Exception as exc:
        status = "ERROR"
        error_msg = str(exc)

    elapsed_sec = round(time.perf_counter() - start, 3)
    chunk_count = len(sources)
    retrieval_hit = chunk_count > 0
    refusal_detected = is_refusal(answer)
    expected_in = bool(item.get("expected_in_syllabus", True))

    if status != "OK":
        pass_check = False
    elif expected_in:
        pass_check = retrieval_hit and (not refusal_detected) and len(answer) > 0
    else:
        pass_check = refusal_detected

    source_pages = []
    for s in sources:
        if isinstance(s, dict):
            meta = s.get("metadata") if isinstance(s.get("metadata"), dict) else {}
            loc = meta.get("loc") if isinstance(meta.get("loc"), dict) else {}
            page = meta.get("page") or meta.get("page_number") or loc.get("pageNumber")
            if page is not None:
                source_pages.append(str(page))

    return {
        "id": item["id"],
        "category": item.get("category", ""),
        "expected_in_syllabus": expected_in,
        "status": status,
        "pass": pass_check,
        "latency_sec": elapsed_sec,
        "retrieved_chunks": chunk_count,
        "retrieval_hit": retrieval_hit,
        "refusal_detected": refusal_detected,
        "source_pages": ",".join(source_pages),
        "answer_chars": len(answer),
        "answer_preview": answer.replace("\n", " ")[:240],
        "answer": answer,
        "error": error_msg,
    }


def main():
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    queries = json.loads(QUERIES_FILE.read_text(encoding="utf-8"))

    rows = []
    print(f"Running {len(queries)} evaluation queries against {ENDPOINT}...\n")

    for q in queries:
        row = evaluate_query(q)
        rows.append(row)
        badge = "PASS" if row["pass"] else "FAIL"
        print(
            f"[{badge}] {row['id']} | {row['latency_sec']}s | "
            f"chunks={row['retrieved_chunks']} | refusal={row['refusal_detected']}"
        )

    ok_rows = [r for r in rows if r["status"] == "OK"]
    avg_latency = round(sum(r["latency_sec"] for r in ok_rows) / len(ok_rows), 3) if ok_rows else 0.0
    in_syl_rows = [r for r in ok_rows if r["expected_in_syllabus"]]
    hit_rate = (
        round(sum(1 for r in in_syl_rows if r["retrieval_hit"]) / len(in_syl_rows) * 100, 1)
        if in_syl_rows
        else 0.0
    )
    oos_rows = [r for r in ok_rows if not r["expected_in_syllabus"]]
    guardrail_rate = (
        round(sum(1 for r in oos_rows if r["refusal_detected"]) / len(oos_rows) * 100, 1)
        if oos_rows
        else 0.0
    )
    overall_pass_rate = round(sum(1 for r in rows if r["pass"]) / len(rows) * 100, 1) if rows else 0.0

    summary = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "chatflow_id": FLOW_ID,
        "total_queries": len(rows),
        "successful_requests": len(ok_rows),
        "overall_pass_rate_pct": overall_pass_rate,
        "avg_latency_sec": avg_latency,
        "in_syllabus_retrieval_hit_rate_pct": hit_rate,
        "out_of_syllabus_refusal_rate_pct": guardrail_rate,
    }

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    json_path = RESULTS_DIR / f"eval_{stamp}.json"
    csv_path = RESULTS_DIR / f"eval_{stamp}.csv"

    json_path.write_text(
        json.dumps({"summary": summary, "results": rows}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    csv_fields = [k for k in rows[0].keys() if k != "answer"]
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=csv_fields)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r[k] for k in csv_fields})

    print("\n=== Capstone Evaluation Summary ===")
    for k, v in summary.items():
        print(f"  {k}: {v}")
    print(f"\nSaved JSON: {json_path}")
    print(f"Saved CSV:  {csv_path}")


if __name__ == "__main__":
    main()
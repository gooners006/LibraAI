import requests
import json
from urllib.parse import quote
import os
import time
import re
API_URL = "https://falcon-api.tiki.vn/ext/v1/chat-stream"

ACCESS_TOKEN = "eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiIzMDYyNzA3NSIsImlhdCI6MTc3MjM4MTY3NCwiZXhwIjoxNzcyNDY4MDc0LCJpc3MiOiJodHRwczovL3Rpa2kudm4iLCJjdXN0b21lcl9pZCI6IjMwNjI3MDc1IiwiZW1haWwiOiJoaWV1ZG82NjI5QGdtYWlsLmNvbSIsImNsaWVudF9pZCI6InRpa2ktc3NvIiwibmFtZSI6IjMwNjI3MDc1Iiwic2NvcGUiOiJzc28iLCJncmFudF90eXBlIjoiZ29vZ2xlIn0.tD5cmYsP04h6VlB0gKzbr053BJc2hNKnoVDWjucgIvpsAnOz7dWb1uN3FvARXYmUO67pcvREZ6ycYQHcC_--go5EXqlu5iIe9NPmbvulOBfFcwzcSU85X3jFJX6-O4dggz89uGd-d0ljh8ZQsk-acle2ntVS4BUe6pH5k3W5XuI_22TFvUKq7hB3JbaSTZB2XqZrPjwRM9Ia3Kz4uYJhxhRDerODRWragEQLJdgNQLLGVZoklhsi1JvJTNtZJVb2srgqUoWnaI9kRX4UBykdVky8yr1pzxZx_YteHjYjJwLg1RjI1L_UnGfpTYzJ9MoCaifWqnI0aAN8sBlg4AvMgbBNNuShBqgRaKOPPiGy4diZZYGhaRgmVzwoUuWtFsV80p6BxnczWAEnK6beL0gIJYejd0-M7YlmfhLa2jv-kZfhuZOgD_BD53cxoA6b6M6R_Ib9TPLruvV57TWEYP97BisS4QvhRY503MKR_w-J8e-2PtLO8w9Qtb91lWpRnGmdrg-npMV5kqn2jwdosl7zhMgxEIBSTz6GmhNHPLdeARKvO0AofYVB91YjOfE7PIZ-8qdvCrzIGfy8TKqVU49h73qFIvdZDCZhD3EKtqZMpqF7dTo9fKZGKn3ZMD4TpT34H9MnfQS9_9XgT62v4R40_us0r76BwCHUfUmFS4JeL4E"

HEADERS = {
    "accept": "*/*",
    "origin": "https://chat-service.tiki.vn",
    "referer": "https://chat-service.tiki.vn/",
    "x-access-token": ACCESS_TOKEN,
    "x-source": "shopping",
    "user-agent": "Mozilla/5.0"
}
base_dir = os.path.dirname(os.path.abspath(__file__))
question_path = os.path.join(base_dir, "125_questions_for_compare.txt")
output_path = os.path.join(base_dir, "result.json")
def count_tokens_approx(text: str) -> int:
    # tách theo word / số / ký tự unicode
    return len(re.findall(r"\w+|[^\s\w]", text, flags=re.UNICODE))
def read_questions(path):
    """
    Read file with format:
    Question 1: ....
    Question 2: ....
    """
    questions = []

    pattern = re.compile(r"^(Question\s+\d+)\s*:\s*(.+)$")

    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue

            m = pattern.match(line)
            if not m:
                continue

            q_id = m.group(1).strip()
            content = m.group(2).strip()

            questions.append((q_id, content))

    return questions
def query_one(question_text):
    params = {
        "content": question_text
    }

    start_time = time.perf_counter()

    resp = requests.get(
        API_URL,
        headers=HEADERS,
        params=params,
        stream=True,
        timeout=120
    )

    # check HTTP
    if resp.status_code != 200:
        raise RuntimeError(f"HTTP {resp.status_code}")

    # ép UTF-8 để tránh lỗi tiếng Việt
    resp.encoding = "utf-8"

    answer = ""
    got_any_text = False

    for raw_line in resp.iter_lines(decode_unicode=True):
        if not raw_line:
            continue

        if not raw_line.startswith("data:"):
            continue

        data_str = raw_line[len("data:"):].strip()

        try:
            obj = json.loads(data_str)
        except json.JSONDecodeError:
            continue

        text = obj.get("text")
        if text:
            got_any_text = True
            answer += text

    end_time = time.perf_counter()

    if not got_any_text:
        raise EmptyResponseError("Empty SSE stream (no text chunks)")

    return answer, end_time - start_time
def query_one_with_retry(question_text, max_retry=5, sleep_sec=3.0):
    last_err = None

    for i in range(max_retry):
        try:
            return query_one(question_text)

        except Exception as e:
            last_err = e
            msg = str(e)

            wait = sleep_sec

            # nếu là rate limit và có retry_after
            if msg.startswith("RATE_LIMIT"):
                m = re.search(r"retry_after=([0-9.]+)", msg)
                if m:
                    wait = float(m.group(1))

            print(f"  retry {i+1}/{max_retry} after {wait}s because: {e}")
            time.sleep(wait)

    raise last_err
def main():
    questions = read_questions(question_path)

    results = []

    for idx, (q_label, question) in enumerate(questions, start=1):
        print("=" * 60)
        print(f"[{idx}/{len(questions)}] START {q_label}")
        print(f"Question: {question}")

        input_tokens = count_tokens_approx(question)
        print(f"Input tokens (approx): {input_tokens}")

        try:
            answer, elapsed = query_one_with_retry(question)
        except Exception as e:
            print(f"[ERROR] {q_label}: {e}")

            results.append({
                "id": q_label,
                "question": question,
                "answer": "",
                "input_tokens_approx": input_tokens,
                "output_tokens_approx": 0,
                "request_time_seconds": None,
                "error": str(e)
            })
            time.sleep(1.0)
            continue

        output_tokens = count_tokens_approx(answer)

        print(f"[DONE] {q_label}")
        print(f"Output tokens (approx): {output_tokens}")
        print(f"Time: {elapsed:.3f} seconds")

        results.append({
            "id": q_label,
            "question": question,
            "answer": answer,
            "input_tokens_approx": input_tokens,
            "output_tokens_approx": output_tokens,
            "request_time_seconds": round(elapsed, 4)
        })

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
class EmptyResponseError(Exception):
    pass
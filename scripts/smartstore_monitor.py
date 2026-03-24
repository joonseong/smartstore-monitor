import os
import json
import requests
from datetime import datetime, timedelta
import anthropic

APIFY_TOKEN = os.environ["APIFY_API_TOKEN"]
ANTHROPIC_KEY = os.environ["ANTHROPIC_API_KEY"]
NOTION_KEY = os.environ["NOTION_API_KEY"]
NOTION_PARENT_ID = os.environ["NOTION_PARENT_PAGE_ID"]

claude = anthropic.Anthropic(api_key=ANTHROPIC_KEY)


def scrape_threads():
    keywords = ["스마트스토어", "스마트스토어 불만", "스마트스토어 후기"]
    all_posts = []
    seen_urls = set()
    seven_days_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")

    for keyword in keywords:
        run_input = {
            "searchQuery": keyword,
            "sort": "recent",
            "after": seven_days_ago,
            "maxPosts": 20,
        }
        # Start actor run
        start_res = requests.post(
            f"https://api.apify.com/v2/acts/igview-owner~threads-search-scraper/runs",
            headers={"Authorization": f"Bearer {APIFY_TOKEN}"},
            json={"runInput": run_input},
            timeout=30,
        )
        run_id = start_res.json()["data"]["id"]

        # Wait for completion
        import time
        for _ in range(60):
            status_res = requests.get(
                f"https://api.apify.com/v2/actor-runs/{run_id}",
                headers={"Authorization": f"Bearer {APIFY_TOKEN}"},
                timeout=10,
            )
            status = status_res.json()["data"]["status"]
            if status in ("SUCCEEDED", "FAILED", "ABORTED"):
                break
            time.sleep(5)

        if status != "SUCCEEDED":
            print(f"Actor run failed for keyword: {keyword}")
            continue

        dataset_id = status_res.json()["data"]["defaultDatasetId"]
        items_res = requests.get(
            f"https://api.apify.com/v2/datasets/{dataset_id}/items",
            headers={"Authorization": f"Bearer {APIFY_TOKEN}"},
            params={"limit": 50},
            timeout=30,
        )

        for item in items_res.json():
            url = item.get("postUrl", "")
            caption = item.get("captionText", "")
            if url and url not in seen_urls and "스마트스토어" in caption:
                seen_urls.add(url)
                all_posts.append(item)

    return all_posts


def analyze_posts(posts):
    if not posts:
        return {"posts": [], "overall_insight": "이번 주 수집된 스마트스토어 관련 게시물이 없습니다."}

    posts_text = ""
    for i, post in enumerate(posts, 1):
        posts_text += f"""
[{i}]
작성자: {post.get('username', '')}
날짜: {post.get('takenAtFormatted', '')}
본문: {post.get('captionText', '')}
URL: {post.get('postUrl', '')}
좋아요: {post.get('likeCount', 0)} / 댓글: {post.get('directReplyCount', 0)}
---"""

    message = claude.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=4096,
        messages=[
            {
                "role": "user",
                "content": f"""다음 Threads 게시물들을 분석해서 JSON으로만 반환하세요. 다른 텍스트는 포함하지 마세요.

{posts_text}

반환 형식:
{{
  "posts": [
    {{
      "index": 1,
      "username": "작성자",
      "url": "URL",
      "date": "날짜",
      "likes": 좋아요수,
      "comments": 댓글수,
      "title": "게시물 첫 문장 요약 (20자 이내)",
      "summary": "본문 2~3문장 요약",
      "key_issue": "핵심 키워드/이슈 (예: 광고비 질문, 초보 셀러 어려움 등)",
      "category": "불만 또는 칭찬 또는 기타",
      "implication": "스마트스토어 운영자/플랫폼 관점 시사점 1~2문장"
    }}
  ],
  "overall_insight": "전체 수집 결과 종합 시사점 3~5줄"
}}""",
            }
        ],
    )

    result_text = message.content[0].text.strip()
    # JSON 코드블록 제거
    if result_text.startswith("```"):
        result_text = result_text.split("```")[1]
        if result_text.startswith("json"):
            result_text = result_text[4:]
    return json.loads(result_text)


def text_to_notion_blocks(text):
    blocks = []
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        if line.startswith("# "):
            blocks.append({"object": "block", "type": "heading_1", "heading_1": {"rich_text": [{"type": "text", "text": {"content": line[2:]}}]}})
        elif line.startswith("## "):
            blocks.append({"object": "block", "type": "heading_2", "heading_2": {"rich_text": [{"type": "text", "text": {"content": line[3:]}}]}})
        elif line.startswith("### "):
            blocks.append({"object": "block", "type": "heading_3", "heading_3": {"rich_text": [{"type": "text", "text": {"content": line[4:]}}]}})
        elif line.startswith("- "):
            blocks.append({"object": "block", "type": "bulleted_list_item", "bulleted_list_item": {"rich_text": [{"type": "text", "text": {"content": line[2:]}}]}})
        elif line == "---":
            blocks.append({"object": "block", "type": "divider", "divider": {}})
        else:
            blocks.append({"object": "block", "type": "paragraph", "paragraph": {"rich_text": [{"type": "text", "text": {"content": line}}]}})
    return blocks


def create_notion_page(result):
    today = datetime.now().strftime("%y.%m.%d")
    posts = result.get("posts", [])
    complaints = sum(1 for p in posts if p.get("category") == "불만")
    praises = sum(1 for p in posts if p.get("category") == "칭찬")
    others = sum(1 for p in posts if p.get("category") == "기타")

    content_lines = [
        f"# {today} 스마트스토어 Threads 모니터링",
        "",
        "## 수집 요약",
        f"- 수집 날짜: {today}",
        f"- 총 게시물 수: {len(posts)}건 (불만: {complaints}건 / 칭찬: {praises}건 / 기타: {others}건)",
        "",
        "---",
        "",
        "## 게시물 목록",
    ]

    for p in posts:
        content_lines += [
            "",
            f"### {p['index']}. {p.get('title', p.get('key_issue', ''))}",
            f"- 원본링크: {p.get('url', '')}",
            f"- 내용 요약: {p.get('summary', '')}",
            f"- 핵심 내용: {p.get('key_issue', '')} [{p.get('category', '')}]",
            f"- 시사점: {p.get('implication', '')}",
        ]

    content_lines += [
        "",
        "---",
        "",
        "## 종합 시사점",
        "",
        result.get("overall_insight", ""),
    ]

    blocks = text_to_notion_blocks("\n".join(content_lines))

    # Notion API: 페이지 생성
    res = requests.post(
        "https://api.notion.com/v1/pages",
        headers={
            "Authorization": f"Bearer {NOTION_KEY}",
            "Content-Type": "application/json",
            "Notion-Version": "2022-06-28",
        },
        json={
            "parent": {"page_id": NOTION_PARENT_ID},
            "properties": {"title": [{"text": {"content": today}}]},
            "children": blocks[:100],  # Notion API 한 번에 최대 100블록
        },
        timeout=30,
    )
    res.raise_for_status()
    page = res.json()
    print(f"Notion 페이지 생성 완료: {page.get('url', '')}")
    return page


if __name__ == "__main__":
    print("1. Threads 게시물 수집 중...")
    posts = scrape_threads()
    print(f"   수집된 게시물: {len(posts)}건")

    print("2. Claude로 분석 중...")
    result = analyze_posts(posts)
    print(f"   분석 완료: {len(result.get('posts', []))}건")

    print("3. Notion 페이지 생성 중...")
    create_notion_page(result)

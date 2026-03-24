# Smartstore Threads Monitor

Threads에서 스마트스토어 관련 게시물을 자동 수집하여 Notion에 정리합니다.

## 실행 주기
매주 월요일 오전 9시 (KST)

## 필요한 GitHub Secrets

| Secret 이름 | 설명 |
|---|---|
| `APIFY_API_TOKEN` | Apify 콘솔 → Settings → Integrations |
| `ANTHROPIC_API_KEY` | console.anthropic.com → API Keys |
| `NOTION_API_KEY` | notion.so/my-integrations |
| `NOTION_PARENT_PAGE_ID` | 부모 페이지 URL의 ID 부분 (`3224d557a42680fc99ccc61b50a8d0d0`) |

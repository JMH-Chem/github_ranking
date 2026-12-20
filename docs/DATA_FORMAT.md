# 데이터 형식 (API v1)

사이트를 배포할 때마다 `data/`의 내용을 아래 JSON 파일로 내보낸다. [실시간 보기](https://jmh-chem.github.io/github_ranking/live/) 페이지는 이 파일들만 읽어서 화면을 그린다. 따라서 데이터가 바뀌면 페이지 코드는 그대로 두고 파일만 다시 만들면 된다.

- 기본 주소: `https://jmh-chem.github.io/github_ranking/api/`
- 만드는 코드: `pipeline/export.py`. 형식은 이 파일의 `SCHEMAS`(JSON Schema)에 고정돼 있고, `tests/test_export.py`가 실제 데이터를 내보내 그 형식을 검사한다.
- 직접 만들기: `python -m pipeline.export --out <폴더>`. 사이트 빌드(`npm run build`, `npm run dev`)는 이 명령을 먼저 실행한다.
- 버전: 모든 파일에 `"schema": 1`이 들어 있다. 기존 필드의 이름이나 뜻이 바뀌면 버전을 올린다. 필드를 새로 추가할 때는 올리지 않는다.

## 파일

| 파일 | 내용 |
|---|---|
| `index.json` | 주차 목록, 떠오르는 레포 주차 목록, 분야 목록, 최신 주차. 페이지가 가장 먼저 읽는 파일 |
| `latest.json` | 최신 주차의 랭킹과 떠오르는 레포를 한 파일에 담은 것 |
| `weeks/<주차>.json` | 한 주의 랭킹. 항목마다 레포 정보와 한국어 설명이 들어 있다 |
| `rising/<주차>.json` | 한 주의 분야별 떠오르는 레포 |
| `repos.json` | 랭킹이나 추천에 한 번이라도 오른 모든 레포의 검색용 목록 |

주차는 ISO 주차 표기(`2026-W51`)를 쓰며, 월요일부터 일요일까지다.

## index.json

```json
{
  "schema": 1,
  "generated_at": "2026-12-20T16:25:00+00:00",
  "latest_week": "2026-W51",
  "categories": [{ "key": "ai-llm", "name": "AI·LLM·에이전트", "hint": "LLM, AI 에이전트, …" }],
  "weeks": [
    { "week": "2026-W51", "start": "2026-12-14", "end": "2026-12-20",
      "captured_at": "2026-12-20T15:30:42+00:00", "count": 15, "new_count": 10,
      "top": ["BitterSecurity/Decepticon", "openai/plugins", "shanraisshan/claude-code-best-practice"] }
  ],
  "rising_weeks": ["2026-W51", "2026-W50"],
  "repo_count": 277
}
```

`weeks`와 `rising_weeks`는 최신순이다. `generated_at`이 바뀌었다는 것은 새 데이터가 올라왔다는 뜻이다. 실시간 보기 페이지는 이 값을 5분마다 확인한다.

## weeks/<주차>.json

```json
{
  "schema": 1,
  "week": "2026-W51", "start": "2026-12-14", "end": "2026-12-20",
  "captured_at": "2026-12-20T15:30:42+00:00",
  "source": "https://github.com/trending?since=weekly",
  "entries": [
    {
      "rank": 1,
      "repo": "BitterSecurity/Decepticon",
      "url": "https://github.com/BitterSecurity/Decepticon",
      "language": "Python",
      "stars_week": 9188, "stars_total": 20879, "forks": 3505,
      "prev_rank": 5, "is_new": false, "weeks_on_chart": 2, "streak": 2,
      "description": "원문(영어) 설명",
      "ko": {
        "one_liner": "한 줄 요약",
        "summary": "상세 설명",
        "features": ["주요 기능", "…"],
        "use_cases": "누가 언제 쓰면 좋은지",
        "category": "security",
        "generated_at": "2026-12-20"
      }
    }
  ]
}
```

- `prev_rank`: 직전에 기록된 주의 순위. 그 주에 없었으면 `null`이다.
- `is_new`: 처음 랭킹에 오른 레포면 `true`. 기록이 시작된 첫 주에는 모두 `false`다.
- `streak`: 이번 주까지 몇 주 연속으로 랭킹에 올랐는지.
- `ko`: 한국어 설명이 아직 없으면 `null`이다. `category`는 `index.json`의 `categories[].key` 중 하나다.

## rising/<주차>.json

```json
{
  "schema": 1,
  "week": "2026-W51",
  "generated_at": "…",
  "categories": [
    { "key": "security", "name": "보안", "repos": [
      { "repo": "owner/name", "url": "https://github.com/owner/name", "language": "Go",
        "reason": "이번 주 ★ +531 · 공개 21일 차",
        "stars": 1200, "stars_week": 531, "stars_week_estimated": false, "age_days": 21,
        "description": "원문 설명", "ko": { "one_liner": "…", "summary": "…", "features": [], "use_cases": "…", "category": "security" } }
    ]}
  ]
}
```

`stars_week_estimated`가 `true`이면 언어별 트렌딩 탭에 없던 신규 레포다. 이때 `stars_week`는 생성 이후 평균 증가 속도로 추정한 값이다.

## repos.json

```json
{
  "schema": 1,
  "generated_at": "…",
  "repos": [
    { "repo": "vllm-project/vllm", "url": "https://github.com/vllm-project/vllm", "language": "Python",
      "stars": 95317, "category": "ai-llm", "one_liner": "한 줄 요약", "description": "원문 설명",
      "weeks": [{ "week": "2026-W43", "rank": 15 }], "rising_weeks": [] }
  ]
}
```

검색용이라 한국어 설명 중 한 줄 요약만 담는다. 전체 설명은 `weeks/`나 `rising/` 파일에 있다.

## 다른 곳에서 쓰기

GitHub Pages라 브라우저에서 바로 불러올 수 있다.

```js
const base = "https://jmh-chem.github.io/github_ranking/api/";
const index = await (await fetch(base + "index.json")).json();
const week = await (await fetch(`${base}weeks/${index.latest_week}.json`)).json();
console.log(week.entries.map((e) => `${e.rank}. ${e.repo} — ${e.ko?.one_liner ?? e.description}`));
```

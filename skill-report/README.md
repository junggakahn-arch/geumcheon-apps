# skill-report — 유용한 AI 스킬·도구 일일 보고 (무료)

금천 웹앱 저장소 안에서 매일 오전 9시(한국시간)에 유용한 AI 스킬·MCP·코딩 도구를
검색·분석해 보고하고, 스킬은 `skill-report/skills/`에 자동 수집합니다.


매일 오전 9시(한국시간)에 유용한 AI 스킬·MCP·코딩 도구를 검색·분석해 보고하고, 스킬은 자동 수집하는 저장소입니다.

## 제약: 모든 설치와 사용은 무료

- 실행: GitHub Actions 무료 (퍼블릭 저장소, 매일 00:00 UTC = 09:00 KST)
- 검색: GitHub Search API, Hacker News(Algolia) — 무료 공개 API
- 분석: Mistral API 무료 티어 (`mistral-small-latest`)
- 보고서: 저장소 `skill-report/reports/` 폴더 + Google Drive 무료 API 업로드
- 설치: 스킬 파일을 `skill-report/skills/` 폴더에 커밋 (유료 서비스 설치 금지)

## 매일 실행되는 흐름

1. **수집**: 최근 2일간 새로 뜬 스킬/MCP/도구를 GitHub·HN에서 수집
2. **분석**: Mistral 무료 API로 순위 + 요약 + 설치 방법 + 추천 이유 생성 (실패 시 규칙 기반 휴리스틱으로 대체)
3. **보고**: `reports/YYYY-MM-DD.md` 생성
4. **설치**: 스킬 형태 상위 항목(최대 3개)의 파일을 `skill-report/skills/`에 저장
5. **업로드**: 구글드라이브 "AI 스킬 일일 보고" 폴더에 업로드 (시크릿 미설정 시 건너뜀)

## 초기 설정 (최초 1회, 전부 무료)

1. **Mistral 무료 API 키**: https://console.mistral.ai 에서 발급 → 저장소 Secrets에 `MISTRAL_API_KEY` 등록
2. **Google Drive 업로드용** (선택 — 없으면 드라이브 업로드만 건너뜀):
   - Google Cloud Console에서 OAuth 클라이언트 (Desktop 앱) 생성 — 무료
   - 로컬에서 `python skill-report/scripts/get_refresh_token.py` 실행해 refresh token 발급
   - Secrets에 `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REFRESH_TOKEN` 등록
3. 이 저장소의 GitHub Actions 탭에서 `daily-skill-report` 워크플로우가 활성화되어 있는지 확인
4. 수동 테스트: Actions → `daily-skill-report` → **Run workflow**

## 폴더 구조

```
.github/workflows/daily-skill-report.yml  # 매일 09:00 KST 스케줄
scripts/run_daily.py                      # 수집·분석·보고·설치 메인
scripts/upload_drive.py                   # 구글드라이브 업로드
scripts/get_refresh_token.py              # Drive OAuth refresh token 발급 (1회)
tests/test_run_daily.py                   # 단위 테스트
reports/                                  # 일일 보고서 (자동 생성)
skills/                                   # 자동 수집된 스킬 (자동 생성)
```

## 운영 참고

- `GITHUB_TOKEN`은 Actions가 자동 제공 — 별도 등록 불필요
- Mistral 무료 티어는 분당 요청 제한이 있어 실패 시 보고서는 휴리스틱 순위로 정상 생성됨
- 설치 단계 실패 시에도 보고서 생성·커밋은 먼저 완료됨 (보고서에 실패 사실 명시)

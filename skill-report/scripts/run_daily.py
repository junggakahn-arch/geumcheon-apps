"""Daily AI skill/tool report: collect -> analyze -> report -> install -> upload to Drive.

Runs on GitHub Actions (free). All network calls use free tiers only.
Stdlib only: no external Python packages.
"""

import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
GITHUB_API = "https://api.github.com"
HN_API = "https://hn.algolia.com/api/v1"
MISTRAL_API = "https://api.mistral.ai/v1"


def http_json(url, headers=None, timeout=30):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "skill-vault-bot"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def http_post_json(url, payload, headers=None, timeout=60):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "skill-vault-bot", **(headers or {})},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


# ---------------------------------------------------------------- collecting

def collect_candidates(since_days=2, github_token=None):
    """Gather candidate skills/tools from free public APIs."""
    since = (datetime.now(timezone.utc) - timedelta(days=since_days)).strftime("%Y-%m-%d")
    headers = {"User-Agent": "skill-vault-bot", "Accept": "application/vnd.github+json"}
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"

    candidates = {}

    def add(source, repo, title, description, url, stars, created, kind):
        key = repo or url
        if key not in candidates:
            candidates[key] = {
                "id": key,
                "source": source,
                "kind": kind,
                "title": title,
                "description": (description or "")[:400],
                "url": url,
                "stars": int(stars or 0),
                "created": created,
            }

    github_queries = [
        (f"topic:claude-skills pushed:>{since}", "skill"),
        (f"topic:agent-skills pushed:>{since}", "skill"),
        (f"topic:mcp-server created:>{since}", "mcp"),
        (f'"agent skills" in:name,description created:>{since} stars:>10', "skill"),
    ]
    for query, kind in github_queries:
        try:
            data = http_json(
                f"{GITHUB_API}/search/repositories?q={urllib.parse.quote(query)}&sort=stars&order=desc&per_page=10",
                headers=headers,
            )
        except Exception as exc:
            print(f"warn: github search failed for {query!r}: {exc}", file=sys.stderr)
            continue
        for item in data.get("items", []):
            add(
                source="github",
                repo=item.get("full_name"),
                title=item.get("name"),
                description=item.get("description"),
                url=item.get("html_url"),
                stars=item.get("stargazers_count"),
                created=item.get("created_at"),
                kind=kind,
            )

    hn_queries = ["MCP server", "agent skills", "coding agent skill"]
    min_ts = int((datetime.now(timezone.utc) - timedelta(days=since_days)).timestamp())
    for query in hn_queries:
        try:
            url = HN_API + "/search_by_date?" + urllib.parse.urlencode({
                "query": query, "tags": "story", "hitsPerPage": 10,
                "numericFilters": f"created_at_i>{min_ts}",
            })
            data = http_json(url)
        except Exception as exc:
            print(f"warn: hn search failed for {query!r}: {exc}", file=sys.stderr)
            continue
        for hit in data.get("hits", []):
            url = hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID')}"
            add(
                source="hackernews",
                repo=None,
                title=hit.get("title"),
                description=f"HN points: {hit.get('points')}, comments: {hit.get('num_comments')}",
                url=url,
                stars=hit.get("points") or 0,
                created=hit.get("created_at"),
                kind="tool",
            )

    return list(candidates.values())


# ---------------------------------------------------------------- scoring

def heuristic_score(c):
    """Fallback ranking: stars (log-scaled) + source bonus + kind bonus."""
    stars = max(c.get("stars", 0), 0)
    import math
    star_score = math.log1p(stars) * 10
    source_bonus = {"github": 15, "hackernews": 5}.get(c.get("source"), 0)
    kind_bonus = {"skill": 10, "mcp": 8, "tool": 0}.get(c.get("kind"), 0)
    return star_score + source_bonus + kind_bonus


def rank_candidates(candidates, limit=15):
    return sorted(candidates, key=heuristic_score, reverse=True)[:limit]


# ---------------------------------------------------------------- analysis (Mistral free tier)

def analyze_with_mistral(candidates, model="mistral-small-latest"):
    """Rank and summarize candidates with the Mistral API (free tier). Returns None on failure."""
    api_key = os.environ.get("MISTRAL_API_KEY")
    if not api_key or not candidates:
        return None
    listing = "\n".join(
        f"- id: {c['id']} | title: {c['title']} | kind: {c['kind']} | stars: {c['stars']} | url: {c['url']} | desc: {c['description']}"
        for c in candidates
    )
    try:
        data = http_post_json(
            f"{MISTRAL_API}/chat/completions",
            {
                "model": model,
                "temperature": 0.2,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "너는 AI 개발 도구 애널리스트다. 후보 스킬/도구 목록을 분석해 한국어 보고를 만든다. "
                            "반드시 아래 JSON 배열 형식만 출력한다. 다른 텍스트는 쓰지 않는다.\n"
                            '[{"id": "...", "rank": 1, "summary": "2-3문장 요약", '
                            '"install": "설치 방법 한 줄 (없으면 확인 불가)", '
                            '"reason": "추천 이유 한 문장", "score": 0-100, '
                            '"is_skill": true|false, "skill_repo": "owner/repo 또는 null"}]'
                        ),
                    },
                    {"role": "user", "content": listing},
                ],
            },
            headers={"Authorization": f"Bearer {api_key}"},
        )
        content = data["choices"][0]["message"]["content"].strip()
        match = re.search(r"\[.*\]", content, re.DOTALL)
        if not match:
            return None
        parsed = json.loads(match.group(0))
        by_id = {c["id"]: c for c in candidates}
        results = []
        for item in parsed:
            c = by_id.get(item.get("id"))
            if c:
                results.append({**c, "analysis": item})
        results.sort(key=lambda r: r["analysis"].get("score", 0), reverse=True)
        return results
    except Exception as exc:
        print(f"warn: mistral analysis failed: {exc}", file=sys.stderr)
        return None


# ---------------------------------------------------------------- report

def render_report(ranked, analyzed, date_str):
    lines = [
        f"# 유용한 AI 스킬·도구 일일 보고 ({date_str})",
        "",
        f"- 후보 수집: {len(ranked)}개 (GitHub, Hacker News)",
        f"- 분석: {'Mistral API (무료 티어)' if analyzed else '규칙 기반 휴리스틱 (Mistral API 실패/미설정)'}",
        "",
    ]
    for i, c in enumerate(ranked, 1):
        a = (c.get("analysis") or {}) if analyzed else {}
        summary = a.get("summary") or c["description"] or "(요약 없음)"
        install = a.get("install") or "(확인 필요)"
        reason = a.get("reason") or f"관심도: stars/points {c['stars']}"
        lines += [
            f"## {i}. {c['title']}",
            f"- 유형: {c['kind']} | 출처: {c['source']} | stars/points: {c['stars']}",
            f"- 링크: {c['url']}",
            f"- 요약: {summary}",
            f"- 설치 방법: {install}",
            f"- 추천 이유: {reason}",
            "",
        ]
    installed = [c for c in ranked if (c.get("analysis") or {}).get("is_skill") and (c.get("analysis") or {}).get("skill_repo")]
    if analyzed:
        lines += ["## 오늘 자동 설치(수집)된 스킬", ""]
        if installed:
            for c in installed:
                lines.append(f"- {c['analysis']['skill_repo']} -> skills/ 폴더에 저장됨")
        else:
            lines.append("- 오늘은 설치 대상 스킬 없음")
        lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------- install skills

def install_skills(ranked, dest_dir="skills", github_token=None, max_install=3):
    """Download SKILL.md (+ small referenced files) from top skill repos into dest_dir."""
    headers = {"User-Agent": "skill-vault-bot"}
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"
    installed = []
    for c in ranked:
        if len(installed) >= max_install:
            break
        a = c.get("analysis") or {}
        repo = a.get("skill_repo") or c.get("id") if c.get("source") == "github" else None
        if not repo or "/" not in str(repo):
            continue
        repo = str(repo)
        name = repo.split("/")[-1]
        try:
            repo_info = http_json(f"{GITHUB_API}/repos/{repo}", headers=headers)
            ref = repo_info.get("default_branch") or "main"
            tree = http_json(f"{GITHUB_API}/repos/{repo}/git/trees/{ref}?recursive=1", headers=headers)
        except Exception as exc:
            print(f"warn: cannot read tree of {repo}: {exc}", file=sys.stderr)
            continue
        skill_files = [t["path"] for t in tree.get("tree", [])
                       if t.get("type") == "blob" and (t["path"] == "SKILL.md" or t["path"].startswith("skills/"))]
        if not skill_files:
            continue
        skill_files = skill_files[:20]
        ok = True
        for path in skill_files:
            try:
                req = urllib.request.Request(
                    f"https://raw.githubusercontent.com/{repo}/{ref}/{path}",
                    headers={"User-Agent": "skill-vault-bot"})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    content = resp.read()
            except Exception as exc:
                print(f"warn: download failed {repo}/{path}: {exc}", file=sys.stderr)
                ok = False
                break
            out = os.path.join(dest_dir, name, path)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            with open(out, "wb") as f:
                f.write(content)
        if ok:
            installed.append({"repo": repo, "dir": os.path.join(dest_dir, name), "files": len(skill_files)})
    return installed


# ---------------------------------------------------------------- main

def main():
    today = datetime.now(KST).strftime("%Y-%m-%d")
    github_token = os.environ.get("GITHUB_TOKEN")
    os.makedirs("reports", exist_ok=True)

    print("== 1/4 collect ==", flush=True)
    candidates = collect_candidates(github_token=github_token)
    print(f"collected {len(candidates)} candidates", flush=True)
    if not candidates:
        print("no candidates today; exiting without report", flush=True)
        return

    ranked = rank_candidates(candidates)
    print("== 2/4 analyze ==", flush=True)
    analyzed = analyze_with_mistral(ranked)
    ranked = analyzed or ranked

    print("== 3/4 report ==", flush=True)
    report = render_report(ranked, bool(analyzed), today)
    report_path = os.path.join("reports", f"{today}.md")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(report)

    print("== 4/4 install skills ==", flush=True)
    try:
        installed = install_skills(ranked, github_token=github_token)
        print(f"installed: {[i['repo'] for i in installed]}", flush=True)
    except Exception as exc:
        print(f"warn: skill install failed: {exc}", file=sys.stderr)
        installed = []
        report += "\n\n> 참고: 오늘 자동 설치 단계가 실패했습니다. 보고서는 정상 생성되었습니다.\n"
        with open(report_path, "w", encoding="utf-8") as f:
            f.write(report)

    with open("candidates_snapshot.json", "w", encoding="utf-8") as f:
        json.dump(ranked, f, ensure_ascii=False, indent=2)

    try:
        from upload_drive import upload_report
        url = upload_report(report_path, today)
        print(f"drive upload ok: {url}", flush=True)
    except Exception as exc:
        print(f"warn: drive upload skipped/failed: {exc}", file=sys.stderr)

    print(f"done. report at {report_path}", flush=True)


if __name__ == "__main__":
    main()

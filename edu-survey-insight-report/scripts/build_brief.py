#!/usr/bin/env python3
"""개별 교육 결과보고서(A4) 생성기

설문 데이터셋(ZIP 또는 폴더)에서 교육 1개(또는 한 교육의 여러 회차·섹션)를 골라
A4 인쇄·PDF용 결과보고서 HTML을 만든다. 수치는 모두 원자료에서 다시 계산한다.

  python build_brief.py --package education_analysis_*.zip --ids 2025-릴레이-01 \
      [--meta meta.json] [--content content.json] --out report.html [--pdf report.pdf]

meta.json    : 데이터에 없는 행정 정보(시간·장소·강사·교육 내용·첨부·사진 등). 모두 선택.
content.json : 요약 문장·시사점·서술형 선별(AI 또는 담당자 작성). 없으면 사실 기반 자동 문장.
"""
import argparse, csv, html, io, json, re, statistics, subprocess, sys, zipfile, base64, mimetypes
from collections import Counter, defaultdict, OrderedDict
from datetime import datetime
from pathlib import Path

# ── 표시 순서·이름 ─────────────────────────────────────────────
# 문항 분류는 원문항 문구가 아니라 표준분석항목ID(대시보드가 붙이는 지표 ID)로 한다.
# 문구가 바뀌어도 같은 ID로 연결되면 자동으로 같은 자리에 들어간다.
SATISFACTION = [  # 교육 만족도(내용·강사·운영)
    "overall_satisfaction", "content_usefulness", "content_satisfaction", "instructor_delivery",
    "instructor_satisfaction", "instruction_composition", "delivery_method_satisfaction",
    "class_duration_satisfaction", "schedule_satisfaction", "program_period_satisfaction",
    "promotion_application_appropriateness",
]
OUTCOME = [  # 교육 효과(학습 성과·행동 의도)
    "goal_attainment", "perceived_practical_help", "participation_goal_achievement_help",
    "learning_effect_ai_ethics", "helpful_content_detail", "recommendation_intent", "split_find_content",
]
DIFFICULTY = ["difficulty_level", "difficulty_appropriateness"]


def classify(sid):
    """목록에 없는 새 지표는 ID 이름으로 추정하고, 그래도 모르면 '기타 평가 문항'에 둔다."""
    if sid in SATISFACTION:
        return "sat"
    if sid in OUTCOME:
        return "out"
    if sid in DIFFICULTY or "difficulty" in sid:
        return "diff"
    if re.search(r"satisfaction|appropriateness|delivery|duration|schedule", sid):
        return "sat"
    if re.search(r"effect|help|attain|intent|achievement|improvement|learning", sid):
        return "out"
    return "other"
SHORT = {
    "overall_satisfaction": "전반적 만족", "content_usefulness": "내용 유익성",
    "instructor_delivery": "강사 전달력", "instruction_composition": "교육 구성",
    "delivery_method_satisfaction": "운영 방식", "class_duration_satisfaction": "교육 시간",
    "schedule_satisfaction": "교육 일정", "goal_attainment": "교육 목표 달성",
    "perceived_practical_help": "학업·연구 활용", "participation_goal_achievement_help": "참여 목적 달성",
    "recommendation_intent": "추천 의향", "split_find_content": "섹션 탐색 용이성",
    "difficulty_level": "난이도", "difficulty_appropriateness": "난이도",
    "content_satisfaction": "내용 만족", "instructor_satisfaction": "강사 만족",
    "program_period_satisfaction": "운영 기간", "promotion_application_appropriateness": "홍보·신청",
    "learning_effect_ai_ethics": "학습 효과", "helpful_content_detail": "도움 된 내용",
}
TRIVIAL = re.compile(r"^[\s.\-·~!?]*$|^(없(음|습니다|어요|다)|无|x|X|없음\.?|특별히 없습니다\.?|딱히 없습니다\.?)$")
CHOICE_TITLES = {
    "respondent_status": "신분", "awareness_channel": "교육을 알게 된 경로",
    "thesis_type": "준비 중인 논문", "participation_purpose": "참여 목적",
    "research_stage": "연구 단계", "prior_level": "사전 경험",
}
STATUS_ORDER = ["학부생", "대학원생", "교수", "교직원", "미분류"]
WEEK = "월화수목금토일"
DEFAULT_HOST = "한양대학교 ERICA학술정보관 학술정보팀"


# ── 데이터 읽기 ────────────────────────────────────────────────
class Package:
    def __init__(self, path: Path):
        self.path = path
        self.zip = zipfile.ZipFile(path) if path.suffix.lower() == ".zip" else None
        if self.zip:
            self.names = {Path(n).name: n for n in self.zip.namelist()}

    def _open(self, name):
        if self.zip:
            if name not in self.names:
                return None
            return io.TextIOWrapper(self.zip.open(self.names[name]), encoding="utf-8-sig")
        p = self.path / name
        return open(p, encoding="utf-8-sig") if p.exists() else None

    def csv(self, name):
        f = self._open(name)
        if f is None:
            return []
        with f:
            return list(csv.DictReader(f))

    def json(self, name):
        f = self._open(name)
        if f is None:
            return {}
        with f:
            return json.load(f)


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def strip_qno(text):
    t = re.sub(r"^\s*(Q\s*\d+|\d+)\s*[.)]\s*", "", text or "").strip()
    return t


def fmt_date(s):
    if not s:
        return ""
    try:
        d = datetime.fromisoformat(s.strip()[:10])
    except ValueError:
        return s
    return f"{d.year}. {d.month}. {d.day}.({WEEK[d.weekday()]})"


def pct(a, b):
    return 0.0 if not b else round(a * 100 / b, 1)


def esc(s):
    return html.escape(str(s if s is not None else ""))


# ── 집계 ──────────────────────────────────────────────────────
def build_data(pkg, ids, meta):
    manifest = pkg.json("manifest.json")
    edus = [e for e in pkg.csv("educations.csv") if e["교육ID"] in ids]
    if not edus:
        sys.exit(f"교육ID를 찾지 못했습니다: {', '.join(ids)}")
    edus.sort(key=lambda e: ids.index(e["교육ID"]))
    part = {p["교육ID"]: p for p in pkg.csv("participation.csv") if p["교육ID"] in ids}
    resp = [r for r in pkg.csv("survey_responses.csv") if r["교육ID"] in ids]
    status_of = {r["비식별응답ID"]: (r.get("응답자신분") or "미분류") for r in resp}
    qa = [a for a in pkg.csv("question_answers.csv") if a["교육ID"] in ids and a.get("분석포함") == "Y"]
    pkg_qual_all = [q for q in pkg.csv("qualitative.csv") if q["교육ID"] in ids]
    qual = [q for q in pkg_qual_all if q.get("분석제외") != "Y"]

    multi = len(ids) > 1
    # 1) 5점 척도 문항: 단일 교육은 원문항별, 여러 회차는 지표(+변형)별
    scale = OrderedDict()
    for a in qa:
        sid = a.get("표준분석항목ID") or ""
        v = num(a.get("수치값"))
        if v is None or a.get("원래응답유형") != "5점척도" or a.get("비교가능성") not in ("A", "B"):
            continue
        key = (sid, a.get("지표변형") or "") if multi else (sid, a.get("원본문항ID"))
        it = scale.setdefault(key, {"sid": sid, "texts": Counter(), "vals": [], "edu": set()})
        it["texts"][strip_qno(a["원문항"])] += 1
        it["vals"].append(int(round(v)))
        it["edu"].add(a["교육ID"])

    def item_view(it):
        vals = it["vals"]
        n = len(vals)
        dist = {k: vals.count(k) for k in range(1, 6)}
        sid = it["sid"]
        view = {
            "sid": sid, "short": SHORT.get(sid, sid), "text": it["texts"].most_common(1)[0][0],
            "n": n, "dist": dist, "mean": round(statistics.mean(vals), 2) if n else None,
        }
        if sid == "difficulty_level":  # v2 양극 척도: 3=적절
            view["kind"] = "bipolar"
            view["ok"] = pct(dist[3], n)
            view["easy"] = pct(dist[1] + dist[2], n)
            view["hard"] = pct(dist[4] + dist[5], n)
        elif sid == "difficulty_appropriateness":  # 구 척도: 방향 미검증 → 분포만
            view["kind"] = "dist_only"
        else:
            view["kind"] = "agree"
            view["top2"] = pct(dist[4] + dist[5], n)
        return view

    items = [item_view(it) for it in scale.values()]
    order = {s: i for i, s in enumerate(SATISFACTION + OUTCOME + DIFFICULTY)}
    groups = defaultdict(list)
    for i in items:
        groups[classify(i["sid"])].append(i)
    key = lambda i: order.get(i["sid"], 99)
    sat, out, diff, other = (sorted(groups[g], key=key) for g in ("sat", "out", "diff", "other"))

    # 2) 응답자 구성(선택형)
    choices = OrderedDict()
    st = Counter(status_of.values())
    choices["respondent_status"] = {
        "title": "신분", "multi": False,
        "rows": sorted(st.items(), key=lambda kv: (STATUS_ORDER.index(kv[0]) if kv[0] in STATUS_ORDER else 9, -kv[1])),
    }
    by_sid = defaultdict(list)
    for a in qa:
        if a.get("원래응답유형") == "선택형" and a.get("표준분석항목ID") not in (None, "", "respondent_status"):
            by_sid[a["표준분석항목ID"]].append(a)
    for sid, rows in by_sid.items():
        multi_ans = "복수" in " ".join(r["원문항"] for r in rows[:3]) or any("," in (r.get("정제값") or "") for r in rows)
        c = Counter()
        for r in rows:
            val = (r.get("정제값") or r.get("원본응답값") or "").strip()
            parts = [p.strip() for p in val.split(",")] if multi_ans else [val]
            for p in parts:
                if p:
                    c[p] += 1
        title = CHOICE_TITLES.get(sid) or strip_qno(rows[0]["원문항"])[:18]
        choices[sid] = {"title": title, "multi": multi_ans, "rows": c.most_common(6),
                        "more": max(0, len(c) - 6)}

    # 3) 서술형
    comments = OrderedDict()
    for q in qual:
        title = strip_qno(q["원문항"])
        comments.setdefault(title, []).append({
            "id": q["비식별주관식ID"], "text": html.unescape(q.get("비식별원문") or "").strip(),
            "who": status_of.get(q["비식별응답ID"], ""), "topic": q.get("주제") or "",
            "type": q.get("의견유형") or "", "edu": q["교육ID"],
        })

    # 서술형 보충: qualitative.csv에 없는 주관식 문항(교육 고유 문항 등)은 question_answers에서 가져온다
    covered = {(q["비식별응답ID"], strip_qno(q["원문항"])) for q in pkg_qual_all}
    for a in qa:
        if a.get("원래응답유형") != "주관식" or a.get("표준분석항목ID") in ("affiliation_major",):
            continue
        t = strip_qno(a["원문항"])
        txt = html.unescape(a.get("정제값") or a.get("원본응답값") or "").strip()
        if not txt or TRIVIAL.match(txt) or (a["비식별응답ID"], t) in covered:
            continue
        comments.setdefault(t, []).append({
            "id": a["문항응답ID"], "text": txt, "who": status_of.get(a["비식별응답ID"], ""),
            "topic": "", "type": "", "edu": a["교육ID"]})

    # 4) 참여·응답 규모
    def ival(x):
        v = num(x)
        return int(v) if v is not None else None
    applicants = sum(ival(e.get("신청자수_기준표")) or 0 for e in edus) or None
    participants = None
    rate_ok = all(part.get(i, {}).get("응답률계산가능") == "Y" for i in ids)
    if rate_ok:
        participants = sum(ival(part[i]["응답률분모"]) or 0 for i in ids)
    else:
        participants = sum(ival(e.get("참여자수_기준표")) or 0 for e in edus) or None

    return {
        "manifest": manifest, "edus": edus, "ids": ids, "multi": multi,
        "n_resp": len(resp), "applicants": applicants, "participants": participants,
        "rate": pct(len(resp), participants) if rate_ok and participants else None,
        "sat": sat, "out": out, "diff": diff, "other": other,
        "choices": choices, "comments": comments,
    }


# ── 자동 문장(사실만) ─────────────────────────────────────────
def auto_findings(d):
    agree = [i for i in d["sat"] + d["out"] if i["kind"] == "agree" and i["n"]]
    lines = []
    if agree:
        hi = max(agree, key=lambda i: i["mean"])
        lo = min(agree, key=lambda i: i["mean"])
        lines.append(f"‘{hi['short']}’ 문항이 5점 만점에 {hi['mean']:.2f}점으로 가장 높았습니다.")
        if lo is not hi:
            lines.append(f"상대적으로 낮은 문항은 ‘{lo['short']}’({lo['mean']:.2f}점)입니다.")
        low = [i for i in agree if i["dist"][1] + i["dist"][2] > 0]
        if low:
            s = ", ".join(f"{i['short']} {i['dist'][1] + i['dist'][2]}명" for i in low)
            lines.append(f"1·2점 응답이 있었던 문항: {s}.")
    nc = sum(len(v) for v in d["comments"].values())
    if nc:
        lines.append(f"서술형 응답은 분석 가능한 {nc}건입니다(무의미 응답 제외).")
    return lines


# ── HTML 조각 ─────────────────────────────────────────────────
def stacked(dist, n, labels=None):
    seg = []
    for k, cls in ((5, "s5"), (4, "s4"), (3, "s3"), (2, "s2"), (1, "s1")):
        c = dist.get(k, 0)
        if not c:
            continue
        w = c * 100 / n
        lab = str(c) if w >= 6 else ""
        seg.append(f'<span class="seg {cls}" style="width:{w:.3f}%" title="{k}점 {c}명">{lab}</span>')
    return f'<div class="stack">{"".join(seg)}</div>'


def likert_rows(items):
    rows = []
    for i in items:
        pos = i["dist"][4] + i["dist"][5]
        if i["kind"] == "agree":
            right = f'<b>{i["mean"]:.2f}<em>/5</em></b><small>응답 {i["n"]}명 · 4·5점 {pos}명</small>'
        elif i["kind"] == "bipolar":
            right = f'<b>{i["mean"]:.2f}<em>/5</em></b><small>3점=적절 · 적절 {i["dist"][3]}명</small>'
        else:
            right = f'<b class="muted">{i["mean"]:.2f}<em>/5</em></b><small>참고 · 척도 방향 미검증</small>'
        rows.append(
            f'<div class="lk"><div class="lk-q"><span class="tag">{esc(i["short"])}</span>{esc(i["text"])}</div>'
            f'{stacked(i["dist"], i["n"])}<div class="lk-r">{right}</div></div>'
        )
    return "".join(rows)


def legend(bipolar=False):
    if bipolar:
        names = ["매우 어려움", "어려움", "적절", "쉬움", "매우 쉬움"]
    else:
        names = ["5 매우 그렇다·매우 만족", "4", "3 보통", "2", "1 전혀 아니다"]
    cls = ["s5", "s4", "s3", "s2", "s1"]
    return '<div class="legend">' + "".join(f'<span><i class="{c}"></i>{esc(n)}</span>' for c, n in zip(cls, names)) + "</div>"


def bar_card(ch, n_resp):
    rows = ch["rows"]
    mx = max([c for _, c in rows] or [1])
    li = "".join(
        f'<li><span class="lab">{esc(k)}</span><span class="cnt">{c}</span>'
        f'<span class="bar"><i style="width:{c * 100 / mx:.1f}%"></i></span></li>' for k, c in rows
    )
    more = f'<p class="more">외 {ch["more"]}개 항목</p>' if ch.get("more") else ""
    sub = '<em>복수 응답</em>' if ch["multi"] else ""
    return f'<div class="card mini"><h4>{esc(ch["title"])}{sub}</h4><ul class="bars">{li}</ul>{more}</div>'


def img_src(path, base):
    p = (base / path) if not Path(path).is_absolute() else Path(path)
    if not p.exists():
        return None
    mime = mimetypes.guess_type(p.name)[0] or "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()


def render(d, meta, content, base_dir):
    e0 = d["edus"][0]
    title = meta.get("title") or (e0["교육명"] if not d["multi"] else f'{e0["교육명"]} 외 {len(d["edus"]) - 1}개 회차')
    kicker = meta.get("kicker") or f'한양대학교 ERICA학술정보관 · {e0.get("교육유형") or "학술정보교육"}'
    subtitle = meta.get("subtitle", "")
    report_date = meta.get("report_date") or datetime.now().strftime("%Y. %-m. %-d.")
    org = meta.get("org") or "ERICA학술정보관 학술정보팀"

    # 개요 표
    if d["multi"]:
        dates = sorted({e["교육시작일"][:10] for e in d["edus"] if e.get("교육시작일")})
        when = f"{fmt_date(dates[0])} ~ {fmt_date(dates[-1])} · {len(d['edus'])}개 회차" if dates else ""
    else:
        s, t = e0.get("교육시작일", "")[:10], e0.get("교육종료일", "")[:10]
        when = fmt_date(s) if s == t or not t else f"{fmt_date(s)} ~ {fmt_date(t)}"
    if meta.get("time"):
        when += f" {meta['time']}"
    overview = OrderedDict([
        ("교육명", title),
        ("일시", when),
        ("방식", meta.get("method") or e0.get("운영방식", "")),
        ("장소", meta.get("place", "")),
        ("주최", meta.get("host") or DEFAULT_HOST),
        ("강사", meta.get("instructor", "")),
        ("대상", meta.get("target") or e0.get("교육대상", "")),
        ("교육 목표", meta.get("goal", "")),
        ("강의자료", meta.get("materials", "")),
    ])
    ov_rows = "".join(f"<tr><th>{esc(k)}</th><td>{esc(v)}</td></tr>" for k, v in overview.items() if v)

    # 핵심 결과 타일
    tiles = []
    if d["participants"]:
        sub = f'신청 {d["applicants"]:,}명' if d["applicants"] else "참여 확인 기준"
        tiles.append((f'{d["participants"]:,}', "명", meta.get("participants_label", "참여 인원"), sub))
    rate = f'참여자 대비 응답률 {d["rate"]:.1f}%' if d["rate"] is not None else "교육 종료 후 응답"
    tiles.append((f'{d["n_resp"]:,}', "명", "만족도 조사 응답", rate))
    pick = {i["sid"]: i for i in d["sat"] + d["out"] if i["kind"] == "agree"}
    kpi_sids = meta.get("kpi") or ["overall_satisfaction", "perceived_practical_help", "recommendation_intent",
                                   "goal_attainment", "instructor_delivery", "content_usefulness"]
    for sid in kpi_sids:
        if sid in pick and len(tiles) < 4:
            i = pick[sid]
            tiles.append((f'{i["mean"]:.2f}', "/ 5", i["short"], f'5점 만점 평균 · 응답 {i["n"]}명'))
    tile_html = "".join(
        f'<div class="kpi{" accent" if k >= 2 else ""}"><div class="big">{esc(a)}<span>{esc(u)}</span></div>'
        f'<div class="kl">{esc(l)}</div><div class="ks">{esc(s)}</div></div>'
        for k, (a, u, l, s) in enumerate(tiles)
    )

    summary = content.get("summary") or ""
    summary_html = f'<p class="lead">{esc(summary)}</p>' if summary else ""

    # 회차 표(여러 회차)
    sessions_html = ""
    if d["multi"]:
        rows = []
        for e in d["edus"]:
            rows.append(f'<tr><td>{esc(e["교육명"])}</td><td>{esc(fmt_date(e.get("교육시작일", "")[:10]))}</td>'
                        f'<td>{esc(e.get("운영방식", ""))}</td><td class="r">{esc(e.get("참여자수_기준표", ""))}</td>'
                        f'<td class="r">{esc(e.get("설문응답수_기준표", ""))}</td></tr>')
        sessions_html = (
            '<section class="blk"><div class="eyebrow">SESSIONS</div><h2>회차 구성</h2>'
            '<table class="tbl"><thead><tr><th>회차</th><th>일자</th><th>방식</th><th class="r">참여</th><th class="r">응답</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></section>')

    # 교육 내용
    cur = meta.get("curriculum") or []
    cur_html = ""
    if cur:
        total = sum(c.get("minutes", 0) for c in cur)
        li = "".join(
            f'<li><span class="no">{k}</span><span class="ct">{esc(c.get("title", ""))}</span>'
            f'<span class="cm">{esc(str(c["minutes"]) + "분") if c.get("minutes") else ""}</span></li>'
            for k, c in enumerate(cur, 1))
        cur_html = (f'<section class="blk"><div class="eyebrow">CURRICULUM</div><h2>교육 내용'
                    f'<span class="aside">{total}분</span></h2><ol class="cur">{li}</ol></section>' if total else
                    f'<section class="blk"><div class="eyebrow">CURRICULUM</div><h2>교육 내용</h2><ol class="cur">{li}</ol></section>')

    att = meta.get("attachments") or []
    att_html = ""
    if att:
        att_html = ('<section class="blk"><div class="eyebrow">ATTACHMENTS</div><h2>첨부</h2><ul class="att">'
                    + "".join(f"<li>{esc(a)}</li>" for a in att) + "</ul></section>")

    # 현장 사진
    photos = meta.get("photos") or []
    photo_html = ""
    if photos:
        figs = []
        for p in photos[:6]:
            src = img_src(p.get("src", ""), base_dir)
            if src:
                figs.append(f'<figure><img src="{src}" alt=""><figcaption>{esc(p.get("caption", ""))}</figcaption></figure>')
        if figs:
            photo_html = ('<section class="blk page-break"><div class="eyebrow">SNAPSHOTS</div><h2>교육 현장</h2>'
                          f'<div class="photos">{"".join(figs)}</div></section>')

    # 응답자 구성
    chs = list(d["choices"].values())[:3]
    ch_cards = "".join(bar_card(c, d["n_resp"]) for c in chs)
    resp_html = (f'<section class="blk"><div class="eyebrow">RESPONDENTS</div><h2>응답자 구성'
                 f'<span class="aside">응답 {d["n_resp"]}명 기준</span></h2><div class="grid3" style="grid-template-columns:repeat({max(len(chs), 2)},1fr)">{ch_cards}</div></section>')

    def lik_block(eyebrow, h, items, note):
        if not items:
            return ""
        return (f'<section class="blk"><div class="eyebrow">{eyebrow}</div><h2>{h}<span class="aside">{note}</span></h2>'
                f'<div class="card">{legend()}{likert_rows(items)}</div></section>')

    sat_html = lik_block("SATISFACTION", "교육 만족도", d["sat"], "오른쪽 숫자는 5점 만점 평균")
    out_html = lik_block("OUTCOMES", "교육 효과", d["out"], "오른쪽 숫자는 5점 만점 평균")
    out_html += lik_block("OTHER ITEMS", "기타 평가 문항", d["other"], "분류 목록에 없는 지표 · 5점 만점 평균")
    diff_html = ""
    if d["diff"]:
        bip = d["diff"][0]["kind"] == "bipolar"
        note = "3점=적절 기준" if bip else "구 척도 · 점수 방향이 검증되지 않아 평균은 참고용"
        diff_html = (f'<section class="blk"><div class="eyebrow">DIFFICULTY</div><h2>난이도<span class="aside">{note}</span></h2>'
                     f'<div class="card">{legend(bip) if bip else legend()}{likert_rows(d["diff"])}</div></section>')

    # 서술형: content.comment_summary가 있으면 요약본, 없으면 원문
    csum = content.get("comment_summary") or []
    cols = []
    if csum:
        for blk in csum:
            qtitle = blk.get("question", "")
            total = blk.get("n") or len(d["comments"].get(qtitle, []))
            groups = []
            for g in blk.get("groups", []):
                quote = f'<q>{esc(g["quote"])}</q>' if g.get("quote") else ""
                groups.append(f'<div class="cg"><div class="cg-h"><b>{esc(g.get("theme", ""))}</b>'
                              f'<span>{esc(g.get("count", ""))}건</span></div><p>{esc(g.get("summary", ""))}</p>{quote}</div>')
            cols.append(f'<div class="ccol"><h4>{esc(blk.get("label") or qtitle)}</h4>'
                        f'<div class="cnt-badge">응답 {total}건</div>{"".join(groups)}</div>')
        aside = "응답을 주제별로 묶어 요약 · 한 응답이 여러 주제에 들어갈 수 있음 · 따옴표는 원문 발췌"
    else:
        max_chars = int(meta.get("comment_max_chars", 300))
        for qtitle, items in d["comments"].items():
            cards = []
            for c in items:
                t = c["text"]
                if len(t) > max_chars:
                    t = t[:max_chars].rstrip() + " …(중략)"
                who = esc(c["who"]) + (f' · {esc(c["edu"])}' if d["multi"] else "")
                cards.append(f'<div class="cmt"><p>{esc(t)}</p><span>{who}</span></div>')
            cols.append(f'<div class="ccol"><h4>{esc(qtitle)}</h4><div class="cnt-badge">{len(items)}건</div>{"".join(cards)}</div>')
        aside = "응답 원문(비식별 처리본) · 아래는 응답자 신분 · 무의미 응답 제외"
    cmt_html = ""
    if cols:
        cmt_html = (f'<section class="blk flow"><div class="eyebrow">COMMENTS</div><h2>서술형 응답'
                    f'<span class="aside">{aside}</span></h2>'
                    f'<div class="ccols n{min(len(cols), 3)}">{"".join(cols)}</div></section>')

    # 근거: HMW
    hmw = content.get("hmw") or []
    hmw_html = ""
    if hmw:
        rows = []
        for k, h in enumerate(hmw, 1):
            ev = "".join(f'<span class="chip">{esc(x)}</span>' for x in h.get("evidence", []))
            rows.append(f'<div class="hm"><div class="hm-no">{k}</div>'
                        f'<div class="hm-a"><div class="hm-lab">관찰</div><p>{esc(h.get("pain", ""))}</p><div>{ev}</div></div>'
                        f'<div class="hm-arrow">→</div>'
                        f'<div class="hm-b"><div class="hm-lab">HMW</div><p>{esc(h.get("hmw", ""))}</p></div></div>')
        hmw_html = ('<section class="blk"><div class="eyebrow">EVIDENCE · HMW</div><h2>근거와 개선 질문'
                    '<span class="aside">관찰(설문 근거) → 어떻게 하면 ~할 수 있을까?</span></h2>'
                    f'<div class="hms">{"".join(rows)}</div></section>')

    # 시사점
    insights = content.get("insights") or []
    auto = not insights
    lines = insights or auto_findings(d)
    next_li = "".join(f"<li>{esc(x)}</li>" for x in lines)
    follow = content.get("next_steps") or []
    follow_html = ""
    if follow:
        follow_html = '<h3>후속 조치</h3><ul class="next">' + "".join(f"<li>{esc(x)}</li>" for x in follow) + "</ul>"
    auto_note = ('<p class="auto">※ 자동 생성된 사실 요약입니다. 담당자 해석·후속 계획은 content.json의 insights·next_steps에 적거나 '
                 '분석 Skill에 작성을 요청하세요.</p>') if auto else ""
    next_html = (f'<section class="blk"><div class="eyebrow">NEXT</div><h2>시사점 및 후속 제안</h2>'
                 f'<ul class="next">{next_li}</ul>{follow_html}{auto_note}</section>')

    m = d["manifest"]
    basis = (f'설문 응답 {d["n_resp"]}건 기준 · 점수는 5점 만점 평균(소수점 셋째 자리에서 반올림) · '
             f'데이터 {esc(m.get("dataset_version_id", "-"))}')
    if d["n_resp"] < 10:
        basis += " · 응답이 10명 미만이라 점수 해석에 주의"
    contact = meta.get("contact", "")
    foot_left = f"한양대학교 ERICA학술정보관 · {title} 결과보고서"

    css = CSS
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)} 결과보고서</title>
<style>{css}
@page {{ @bottom-left {{ content: "{esc(foot_left)}"; }} @top-right {{ content: "{esc(org)} · {esc(report_date)}"; }} }}
</style></head>
<body>
<div class="toolbar noprint"><button onclick="window.print()">PDF로 저장 / 인쇄 (A4)</button>
<span>인쇄 창에서 ‘대상: PDF로 저장’, 용지 A4, ‘배경 그래픽’ 켜기</span></div>
<main class="paper">
<header class="cover">
  <div class="kicker">{esc(kicker)}</div>
  <h1>교육 <em>결과보고서</em></h1>
  <div class="ttl">{esc(title)}</div>
  {f'<div class="sub">{esc(subtitle)}</div>' if subtitle else ''}
</header>
<section class="blk"><div class="eyebrow">OVERVIEW</div><h2>교육 개요</h2><table class="ov">{ov_rows}</table></section>
<section class="blk"><div class="eyebrow">KEY RESULTS</div><h2>핵심 결과</h2><div class="kpis n{len(tiles)}">{tile_html}</div>{summary_html}</section>
{sessions_html}{cur_html}{att_html}
<p class="basis">{basis}</p>
{photo_html}
{resp_html}{sat_html}{out_html}{diff_html}
{cmt_html}
{hmw_html}
{next_html}
{f'<p class="contact">문의: {esc(contact)}</p>' if contact else ''}
</main></body></html>"""


CSS = r"""
:root{--ink:#16202c;--sub:#5b6573;--line:#e3e7ee;--soft:#f5f7fa;--brand:#0e4a84;--brand2:#2a78d6;
--s5:#0e4a84;--s4:#5b9bdc;--s3:#cfd6df;--s2:#f2a77f;--s1:#d9534f}
*{box-sizing:border-box}
html{-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{margin:0;background:#e9edf2;color:var(--ink);font:13px/1.55 Pretendard,"Pretendard Variable","Malgun Gothic","맑은 고딕","Apple SD Gothic Neo","Noto Sans KR",sans-serif;word-break:keep-all}
.toolbar{position:sticky;top:0;z-index:5;display:flex;gap:12px;align-items:center;justify-content:center;padding:10px;background:#16202c;color:#cfd6df;font-size:12px}
.toolbar button{background:var(--brand2);color:#fff;border:0;border-radius:6px;padding:8px 14px;font:inherit;font-weight:700;cursor:pointer}
.paper{width:210mm;margin:18px auto;background:#fff;padding:16mm 15mm 18mm;box-shadow:0 2px 14px rgba(0,0,0,.12)}
.cover{border-bottom:2px solid var(--ink);padding-bottom:10px;margin-bottom:4px}
.kicker{display:inline-block;background:#e8f0fa;color:var(--brand);font-weight:700;font-size:11.5px;padding:4px 10px;border-radius:999px}
h1{font-size:28px;line-height:1.2;margin:8px 0 2px;letter-spacing:-.5px}
h1 em{font-style:normal;color:var(--brand2)}
.ttl{font-size:16px;font-weight:700}
.sub{color:var(--sub);font-size:12.5px;margin-top:2px}
.blk{margin-top:13px;break-inside:avoid}
.blk.flow{break-inside:auto}
.eyebrow{font-size:10px;font-weight:800;letter-spacing:.12em;color:var(--brand2)}
h2{font-size:17px;margin:1px 0 8px;display:flex;align-items:baseline;gap:8px}
h2 .aside{margin-left:auto;font-size:10.5px;font-weight:500;color:var(--sub)}
h3{font-size:13px;margin:12px 0 6px}
h2,.eyebrow,.ccol h4,.cnt-badge{break-after:avoid}
.ov{width:100%;border-collapse:collapse;font-size:12.5px}
.ov th{width:92px;text-align:left;background:var(--soft);color:#323c49;font-weight:700;padding:4px 10px;border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
.ov td{padding:4px 12px;border-top:1px solid var(--line);border-bottom:1px solid var(--line)}
.kpis{display:grid;gap:10px}
.kpis.n4{grid-template-columns:repeat(4,1fr)}.kpis.n3{grid-template-columns:repeat(3,1fr)}.kpis.n2{grid-template-columns:repeat(2,1fr)}
.kpi{border:1px solid var(--line);border-radius:10px;padding:10px 14px}
.kpi .big{font-size:28px;font-weight:800;letter-spacing:-.5px;line-height:1.1}
.kpi .big span{font-size:14px;font-weight:700;margin-left:2px}
.kpi.accent .big{color:var(--brand2)}
.kl{font-weight:700;font-size:12px;margin-top:4px}
.ks{color:var(--sub);font-size:10.5px}
.lead{margin:10px 0 0;padding:10px 12px;background:var(--soft);border-left:3px solid var(--brand2);border-radius:4px}
.tbl{width:100%;border-collapse:collapse;font-size:11.5px}
.tbl th,.tbl td{padding:5px 8px;border-bottom:1px solid var(--line);text-align:left}
.tbl th{background:var(--soft)}.r{text-align:right!important}
.cur{list-style:none;margin:0;padding:0}
.cur li{display:flex;gap:10px;align-items:center;padding:6px 4px;border-bottom:1px solid var(--line)}
.cur .no{width:20px;height:20px;border-radius:50%;background:#e8f0fa;color:var(--brand);font-weight:800;font-size:11px;display:flex;align-items:center;justify-content:center;flex:none}
.cur .ct{flex:1}.cur .cm{color:var(--sub);font-size:11.5px}
.att{margin:0;padding-left:18px}
.basis{font-size:10.5px;color:var(--sub);margin:8px 0 0}
.photos{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.photos img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:6px;border:1px solid var(--line)}
.photos figcaption{font-size:11px;color:var(--sub);margin-top:2px}
.photos figure{margin:0}
.grid3{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
.card{border:1px solid var(--line);border-radius:10px;padding:12px 14px}
.mini h4{margin:0 0 8px;font-size:12.5px;display:flex;justify-content:space-between}
.mini h4 em{font-style:normal;font-weight:500;color:var(--sub);font-size:10.5px}
.bars{list-style:none;margin:0;padding:0}
.bars li{display:grid;grid-template-columns:1fr auto;column-gap:6px;font-size:11.5px;margin-bottom:4px}
.bars .lab{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bars .cnt{font-weight:800}
.bars .bar{grid-column:1/3;height:5px;background:#eef1f5;border-radius:3px;margin-top:2px}
.bars .bar i{display:block;height:100%;background:var(--brand2);border-radius:3px}
.more{margin:2px 0 0;color:var(--sub);font-size:10.5px}
.legend{display:flex;gap:12px;justify-content:flex-end;font-size:10.5px;color:var(--sub);margin-bottom:6px;flex-wrap:wrap}
.legend i{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:4px;vertical-align:-1px}
.s5{background:var(--s5)}.s4{background:var(--s4)}.s3{background:var(--s3)}.s2{background:var(--s2)}.s1{background:var(--s1)}
.lk{display:grid;grid-template-columns:1fr 36% 92px;gap:12px;align-items:center;padding:6px 0;border-top:1px solid var(--line)}
.lk-q{font-size:12px}
.tag{display:inline-block;font-size:10px;font-weight:700;color:var(--brand);background:#e8f0fa;border-radius:4px;padding:1px 6px;margin-right:6px}
.stack{display:flex;height:18px;border-radius:4px;overflow:hidden;background:#f0f2f5}
.seg{display:flex;align-items:center;justify-content:center;font-size:10px;font-weight:700;color:#fff}
.seg.s3{color:#3b4552}
.lk-r{text-align:right;line-height:1.2}
.lk-r b{display:block;font-size:16px;color:var(--brand2)}
.lk-r b em{font-style:normal;font-size:10px;color:var(--sub);font-weight:600;margin-left:1px}
.lk-r b.muted{color:var(--sub);font-size:12px}
.lk-r small{font-size:9.5px;color:var(--sub)}
.ccols{display:grid;gap:10px}.ccols.n1{grid-template-columns:1fr}.ccols.n2{grid-template-columns:1fr 1fr}.ccols.n3{grid-template-columns:repeat(3,1fr)}
.ccol{border:1px solid var(--line);border-radius:10px;padding:10px 12px;background:#fcfdfe}
.ccol h4{margin:0 0 4px;font-size:12px;line-height:1.4}
.cnt-badge{display:inline-block;font-size:10.5px;font-weight:700;color:var(--brand);background:#e8f0fa;border-radius:4px;padding:1px 6px;margin-bottom:6px}
.cmt{background:#fff;border:1px solid var(--line);border-radius:6px;padding:7px 9px;margin-bottom:6px;break-inside:avoid}
.cmt p{margin:0;font-size:11.5px}
.cmt span{display:block;font-size:10px;color:var(--sub);margin-top:2px}
.next{margin:0;padding-left:18px}
.next li{margin-bottom:5px}
.next li::marker{color:var(--brand2)}
.auto{font-size:10.5px;color:#a0621d;background:#fff7ec;border-radius:4px;padding:6px 8px;margin-top:8px}
.contact{margin-top:18px;font-size:11px;color:var(--sub);border-top:1px solid var(--line);padding-top:8px}
.cg{background:#fff;border:1px solid var(--line);border-radius:6px;padding:7px 9px;margin-bottom:6px;break-inside:avoid}
.cg-h{display:flex;justify-content:space-between;align-items:baseline;font-size:12px}
.cg-h span{font-size:10.5px;font-weight:700;color:var(--brand)}
.cg p{margin:2px 0 0;font-size:11.5px}
.cg q{display:block;margin-top:4px;font-size:10.5px;color:var(--sub);quotes:"“" "”"}
.hms{border:1px solid var(--line);border-radius:10px;padding:2px 12px}
.hm{display:grid;grid-template-columns:22px 1fr 18px 1fr;gap:10px;align-items:center;padding:9px 0;border-top:1px solid var(--line);break-inside:avoid}
.hm:first-child{border-top:0}
.hm-no{width:22px;height:22px;border-radius:50%;background:var(--brand);color:#fff;font-weight:800;font-size:11px;display:flex;align-items:center;justify-content:center}
.hm-lab{font-size:9.5px;font-weight:800;letter-spacing:.08em;color:var(--sub)}
.hm p{margin:1px 0 3px;font-size:11.5px}
.hm-b{background:#eef4fc;border-radius:6px;padding:6px 9px}
.hm-b p{font-weight:700;color:var(--brand)}
.hm-arrow{color:var(--brand2);font-weight:800;text-align:center}
.chip{display:inline-block;font-size:9.5px;background:var(--soft);border:1px solid var(--line);border-radius:999px;padding:0 7px;margin:0 4px 2px 0;color:#3b4552}
@page{size:A4;margin:14mm 13mm 15mm;
  @bottom-left{font:9px Pretendard,"Malgun Gothic",sans-serif;color:#7a8492}
  @bottom-right{content:counter(page) " / " counter(pages);font:9px Pretendard,"Malgun Gothic",sans-serif;color:#7a8492}
  @top-right{font:9px Pretendard,"Malgun Gothic",sans-serif;color:#7a8492}}
@media print{
  body{background:#fff}
  .noprint{display:none!important}
  .paper{width:auto;margin:0;padding:0;box-shadow:none}
  .page-break{break-before:page}
  .ccol{break-inside:auto}
}
@media screen{.page-break{border-top:1px dashed #c7cfda;margin-top:22px;padding-top:2px}}
"""


def write_facts(d, path):
    """content.json 작성용 사실 자료(수치·서술형 원문 전체)와 빈 content 틀."""
    L = [f"# 결과보고서 작성 자료 — {d['edus'][0]['교육명']} ({', '.join(d['ids'])})", "",
         f"- 응답 {d['n_resp']}명 · 참여 {d['participants'] or '-'}명 · 응답률 {str(d['rate']) + '%' if d['rate'] is not None else '계산 불가'}",
         f"- 데이터 {d['manifest'].get('dataset_version_id', '-')} · 범위 {d['manifest'].get('export_scope', 'ALL')}", ""]
    for g, name in (("sat", "교육 만족도"), ("out", "교육 효과"), ("diff", "난이도"), ("other", "기타 평가 문항")):
        if not d[g]:
            continue
        L.append(f"## {name}")
        for i in d[g]:
            dist = " ".join(f"{k}점 {i['dist'][k]}" for k in range(5, 0, -1))
            note = " (구 척도: 평균은 참고, 방향 미검증)" if i["kind"] == "dist_only" else (" (3=적절)" if i["kind"] == "bipolar" else "")
            L.append(f"- [{i['sid']}] {i['short']} — 평균 {i['mean']:.2f}/5, n={i['n']} | {dist}{note} | {i['text']}")
        L.append("")
    L.append("## 응답자 구성")
    for c in d["choices"].values():
        L.append(f"- {c['title']}: " + ", ".join(f"{k} {v}" for k, v in c["rows"]))
    L.append("")
    L.append("## 서술형 원문 (comment_summary.question에는 아래 ### 제목을 그대로 쓴다)")
    for q, items in d["comments"].items():
        L.append(f"### {q}")
        L.append(f"(응답 {len(items)}건)")
        for c in items:
            L.append(f"- [{c['id']}] ({c['who']}) {c['text']}")
        L.append("")
    Path(path).write_text("\n".join(L), encoding="utf-8")
    skel = {
        "summary": "TODO 핵심 결과 한두 문장(점수는 5점 만점 평균)",
        "comment_summary": [{"question": q, "label": "TODO 짧은 제목", "groups": [
            {"theme": "TODO", "count": 0, "summary": "TODO", "quote": "원문 발췌(선택)"}]} for q in d["comments"]],
        "hmw": [{"pain": "TODO 관찰", "evidence": ["TODO 점수 또는 서술형 n건"], "hmw": "어떻게 하면 …할 수 있을까?"}],
        "insights": ["TODO"], "next_steps": ["TODO … — HMW 1"],
    }
    sk = Path(path).with_name("content_skeleton.json")
    sk.write_text(json.dumps(skel, ensure_ascii=False, indent=2), encoding="utf-8")
    return sk


def check_content(d, content):
    warn = []
    if d["n_resp"] < 10:
        warn.append(f"응답 {d['n_resp']}명 — 표본이 작아 시사점은 단정하지 말고 HMW는 1~2개로 줄이세요")
    qs = set(d["comments"])
    for b in content.get("comment_summary") or []:
        if b.get("question") not in qs:
            warn.append(f"comment_summary.question이 데이터 문항과 다름: {b.get('question')}")
        for g in b.get("groups", []):
            if g.get("count", 0) > len(d["comments"].get(b.get("question"), [])):
                warn.append(f"주제 건수가 응답 수보다 큼: {g.get('theme')}")
    if d["comments"] and not content.get("comment_summary"):
        warn.append("comment_summary 없음 → 서술형 원문을 그대로 싣습니다")
    if not content.get("hmw"):
        warn.append("hmw 없음 → 근거와 개선 질문 블록이 빠집니다")
    if not content.get("insights"):
        warn.append("insights 없음 → 자동 사실 요약을 싣습니다")
    blob = json.dumps(content, ensure_ascii=False)
    if "TODO" in blob:
        warn.append("TODO가 남아 있습니다")
    if re.search(r"\d+(\.\d+)?\s*%", blob):
        warn.append("백분율(%) 표기가 있습니다 — 점수는 5점 만점 평균으로 쓰는 것이 원칙입니다(응답률 제외)")
    return warn


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--package", required=True, help="설문 데이터셋 ZIP 또는 압축을 푼 폴더")
    ap.add_argument("--ids", required=True, help="교육ID(여러 회차는 쉼표로)")
    ap.add_argument("--meta", help="행정 정보 JSON")
    ap.add_argument("--content", help="요약·시사점·서술형 선별 JSON")
    ap.add_argument("--out", help="결과보고서 HTML 경로")
    ap.add_argument("--facts", help="작성 자료(.md)와 content_skeleton.json을 만들고 끝냄")
    ap.add_argument("--pdf", help="PDF도 만들기(크롬·엣지 필요)")
    ap.add_argument("--browser", help="크롬/엣지 실행 파일 경로")
    a = ap.parse_args()

    ids = [s.strip() for s in a.ids.split(",") if s.strip()]
    meta = json.loads(Path(a.meta).read_text(encoding="utf-8")) if a.meta else {}
    content = json.loads(Path(a.content).read_text(encoding="utf-8")) if a.content else {}
    base = Path(a.meta).parent if a.meta else Path(".")
    d = build_data(Package(Path(a.package)), ids, meta)
    if a.facts:
        sk = write_facts(d, a.facts)
        print(f"작성 자료: {a.facts}\n빈 content 틀: {sk}")
        return
    if not a.out:
        sys.exit("--out 또는 --facts가 필요합니다.")
    for w in check_content(d, content):
        print("경고:", w)
    Path(a.out).write_text(render(d, meta, content, base), encoding="utf-8")
    print(f"HTML: {a.out}  (응답 {d['n_resp']}명, 척도 문항 {len(d['sat']) + len(d['out']) + len(d['diff']) + len(d['other'])}개, "
          f"서술형 {sum(len(v) for v in d['comments'].values())}건)")
    if a.pdf:
        cands = [a.browser] if a.browser else [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            "google-chrome", "chromium", "msedge"]
        out = Path(a.out).resolve().as_uri()
        for b in cands:
            try:
                subprocess.run([b, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                                f"--print-to-pdf={Path(a.pdf).resolve()}", out],
                               check=True, capture_output=True, timeout=120)
                print(f"PDF: {a.pdf}")
                break
            except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
                continue
        else:
            try:  # 크롬·엣지가 없으면 playwright로 시도
                from playwright.sync_api import sync_playwright
                with sync_playwright() as p:
                    br = p.chromium.launch()
                    pg = br.new_page()
                    pg.goto(out)
                    pg.pdf(path=str(Path(a.pdf).resolve()), prefer_css_page_size=True, print_background=True)
                    br.close()
                print(f"PDF: {a.pdf}")
            except Exception:
                print("PDF를 만들지 못했습니다. HTML을 브라우저로 열어 ‘PDF로 저장’을 쓰세요.")


if __name__ == "__main__":
    main()

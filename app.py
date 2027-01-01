"""PrepFox Streamlit dashboard."""
import calendar
import json
from datetime import date, datetime
from html import escape
from pathlib import Path
import streamlit as st
import backup
import eiken
import grade1
import eiken_ui
from learning import RUBRIC, RUBRIC_LABELS
from jobs import Batch, submit_grade
from diagnostics import read_logs
from difficulty import DIFFICULTIES, difficulty_label
from providers import CODEX_MODELS, NANO_MODELS, PROVIDERS, ProviderError, catalog, key_from
from store import Store, timestamp, JST
from syllabus import DOMAINS, SKILLS as AWS_SKILLS, EXAM_URL, skill_ids

st.set_page_config(page_title="PrepFox", page_icon="🦊", layout="wide")
# Keep presentation separate from routing and learning logic.
st.markdown("<style>" + Path(__file__).with_name("style.css").read_text(encoding="utf-8") + "</style>",
            unsafe_allow_html=True)
s = st.session_state
# Cookies are read at connection time. Keep a switch in session state as well
# so it takes effect immediately, even before the next browser connection.
if "preferred_exam" not in s:
    s.preferred_exam = "eiken" if st.context.cookies.get("prepfox_exam") == "eiken" else "aws"
if s.pop("save_exam_preference", False):
    value = "eiken" if s.preferred_exam == "eiken" else "aws"
    st.html(f"""<script>
        document.cookie = "prepfox_exam={value}; Max-Age=31536000; Path=/; SameSite=Lax"
            + (location.protocol === "https:" ? "; Secure" : "");
    </script>""", unsafe_allow_javascript=True)

raw_scope = st.query_params.get("scope", "")
question_id = st.query_params.get("q", "")
exam = st.query_params.get("exam")
if exam not in ("aws", "eiken"):
    # Older AWS links have a scope or question ID but no exam parameter.
    if raw_scope in eiken.TASKS or raw_scope in grade1.AREAS:
        exam = "eiken"
    elif raw_scope or question_id:
        exam = "aws"
    else:
        exam = s.preferred_exam
is_eiken = exam == "eiken"
SKILLS = eiken.TASKS if is_eiken else AWS_SKILLS

def ui(aws, english):
    return english if is_eiken else aws

try:
    store=Store(exam=exam)
except (OSError, ValueError):
    st.error(ui("学習データを開けません。JSON ファイルの権限と形式を確認し、必要に応じてバックアップを復元してください。",
                "Cannot open EIKEN data. Check file permissions and the JSON format."))
    st.stop()

work=s.setdefault("eiken_work", {}) if is_eiken else s
for key,value in {"nano_key":"","catalog_chat":list(CODEX_MODELS),"catalog_nano":list(NANO_MODELS)}.items():
    if key not in s: s[key]=value
prefs=store.settings()
bookmark_count=len(store.questions(bookmarked=True))
EXAM_TITLE=ui("AWS 認定ソリューションアーキテクト – プロフェッショナル（SAP-C03）", "EIKEN Grade 1")
if is_eiken:
    scope = raw_scope if raw_scope in SKILLS or raw_scope in grade1.AREAS else ""
else:
    scope = raw_scope if raw_scope in SKILLS or (raw_scope and skill_ids(raw_scope)) else ""

def route_params(scope="", question_id=None):
    params = {"exam": exam} if is_eiken or exam != s.preferred_exam else {}
    if scope:
        params["scope"] = scope
    if question_id:
        params["q"] = question_id
    return params

def go(page, scope="", question_id=None):
    st.switch_page(pages[page],query_params=route_params(scope,question_id))

def link(page, label, scope="", question_id=None, **kwargs):
    st.page_link(pages[page],label=label,query_params=route_params(scope,question_id),**kwargs)

def stats_html(prefix, pane=False):
    m=store.stats(prefix,len(skill_ids(prefix)))
    values=[("問題数",str(m["questions"])),("回答数",str(m["attempts"])),
            ("平均点",f'{m["average_score"]:g}' if m["average_score"] is not None else "—")]
    items="".join(f"<span>{label}<b>{escape(value)}</b></span>" for label,value in values)
    if pane:
        coverage=""
        if prefix not in SKILLS:
            covered,total=m["covered"],m["total"]
            coverage=f'<div class="prepfox-coverage"><span>学習済みスキル　{covered}/{total}</span><progress value="{covered}" max="{max(total,1)}" aria-label="学習済みスキル {covered}/{total}"></progress></div>'
        st.markdown(f'<div class="prepfox-stats-pane"><div class="prepfox-stats">{items}</div>{coverage}</div>',unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="prepfox-stats prepfox-row-stats">{items}</div>',unsafe_allow_html=True)

def breadcrumb(prefix):
    if not prefix:
        return
    parts=prefix.split(".")
    domain=next(d for d in DOMAINS if d["id"]==parts[0])
    trail=[domain]
    if len(parts)>=2:
        task=next(t for t in domain["tasks"] if t["id"]==".".join(parts[:2]))
        trail.append(task)
    if len(parts)==3:
        trail.append(SKILLS[prefix])
    with st.container(horizontal=True,gap=None,key="breadcrumbs",vertical_alignment="center",wrap=True):
        link("Study","学習")
        for i,item in enumerate(trail):
            st.markdown("/",width="content")
            crumb=f'{item["id"]} · {item["title"]}'
            if i<len(trail)-1:
                link("Study",crumb,item["id"])
            else:
                st.markdown(crumb,width="content")

grades=work.setdefault("grades",{})
study_jobs=work.setdefault("study_jobs",{}) if is_eiken else {}

# Refresh only the controls during batches. Rebuilding the question list
# while someone is typing can shift their form down the page.
@st.fragment(run_every=1 if not is_eiken and "generation_job" in work and work["generation_job"].total>1 else None)
def question_actions(prefix):
    busy="generation_job" in work
    with st.container(horizontal=True,wrap=False,vertical_alignment="bottom",gap="small"):
        generate=st.button(ui(f"問題を生成（{difficulty_label(prefs['difficulty'])}）","Generate prompt"),key=f"gen-{prefix}",
                           type="primary",icon=":material/auto_awesome:",disabled=busy)
        quantity=st.selectbox(ui("数量","Quantity"),range(1,6),key=f"quantity-{prefix}",width=82,disabled=busy)
    if generate and not busy:
        work["generation_job"]=Batch(store,prefix,quantity,prefs,key_from(s.nano_key))
        st.rerun()

@st.fragment(run_every=.5)
def background_status():
    finished = [ident for ident, future in study_jobs.items() if future.done()]
    for ident in finished:
        try:
            study_jobs.pop(ident).result()
        except Exception as exc:
            s[f"study-error-{ident}"] = eiken.error_message(exc)
    if finished:
        st.rerun()
    for ident,(future,answer) in list(grades.items()):
        if future.done():
            del grades[ident]
            try:
                s[f"graded-{ident}"]=future.result()
            except Exception as exc:
                message=eiken.error_message(exc) if is_eiken else (str(exc) if isinstance(exc,ProviderError) else "処理に失敗しました。")
                s[f"failed-{ident}"]=(answer,message)
            st.rerun()
    if grades:
        st.caption(ui(f"AI 採点中 · {len(grades)} 件",f"Reviews in progress · {len(grades)}"))
    job=work.get("generation_job")
    if not job:
        if "batch_status" in work:
            level,message=work["batch_status"]
            getattr(st,level)(message)
        return
    running=job.worker.is_alive()
    # Only refresh list views. A Study form can contain an unsubmitted draft.
    if page in (pages["Questions"],pages["Logs"]) and job.saved and work.get("last_list_save")!=job.saved[-1][1]:
        st.rerun()
    if running:
        with st.container(horizontal=True,vertical_alignment="center"):
            st.caption(ui(f"{job.model} で問題を生成中…", f"Generating with {job.model}…") + f"  {len(job.saved)+len(job.errors)}/{job.total}")
            if st.button(ui("生成を停止","Stop generation"),key="cancel-generation",icon=":material/stop_circle:"):
                job.cancel()
            else:
                return
    work.pop("generation_job",None)
    if job.cancelled:
        notice=("info",ui(f"問題生成を停止しました。保存済み：{len(job.saved)} 件",f"Generation stopped. Saved {len(job.saved)}."))
    elif job.errors:
        notice=("error",ui(f"保存済み：{len(job.saved)} 件 · 失敗：{len(job.errors)} 件 · {job.errors[0]}",
                           f"Saved {len(job.saved)} · Failed {len(job.errors)} · {job.errors[0]}"))
    else:
        if job.total==1 and page==pages["Study"] and scope==job.scope and scope not in SKILLS:
            go("Study",*job.saved[0])
        notice=("success",ui(f"問題を {len(job.saved)} 件生成しました。",f"Prompts generated · {len(job.saved)}"))
    if is_eiken:
        # Unmount the polling fragment once and refresh every saved question.
        # Preserve an active writing draft when new prompts arrive.
        if (job.saved and page == pages["Study"] and scope == job.scope
                and not s.get(f"answer-text-{question_id}")):
            st.query_params["q"] = job.saved[-1][1]
        work["generation_notice"] = (*notice, [])
        st.rerun()
    if job.total>1:
        # Stay inside this fragment, even on cancellation or partial failure.
        work["batch_status"]=notice
        getattr(st,notice[0])(notice[1])
        return
    work["generation_notice"]=(*notice,list(job.saved))
    st.rerun()

def hierarchy_row(item):
    with st.container(border=True,key=f'hierarchy-row-{item["id"]}'):
        left,right=st.columns([6,3],vertical_alignment="center")
        with left:
            label=f'{item["id"]} · {item["title"]}'
            link("Study",label,item["id"],width="stretch",icon=":material/chevron_right:",icon_position="right")
            st.caption(item["description"] + (f'（出題比率 {item["weight"]}%）' if "weight" in item else ""))
        with right:
            stats_html(item["id"])

def study():
    if is_eiken:
        eiken_ui.practice(store, scope, question_id, grades, link, question_actions, bookmark_button, delete_panel)
        return
    prefix=scope
    breadcrumb(prefix)
    if not prefix:
        stats_html("",True); question_actions("")
        with st.container(key="hierarchy"):
            for d in DOMAINS: hierarchy_row(d)
    elif prefix in SKILLS:
        skill=SKILLS[prefix]
        st.header(f'スキル {prefix}: {skill["title"]}',anchor=False)
        stats_html(prefix,True); question_actions(prefix)
        skill_questions(prefix)
    elif "." not in prefix:
        domain=next(d for d in DOMAINS if d["id"]==prefix)
        st.header(f'分野 {domain["id"]}: {domain["title"]}',anchor=False)
        stats_html(prefix,True); question_actions(prefix)
        st.subheader("タスク",anchor=False)
        with st.container(key="hierarchy"):
            for task in domain["tasks"]: hierarchy_row(task)
    else:
        domain=next(d for d in DOMAINS if d["id"]==prefix.split(".")[0])
        task=next(t for t in domain["tasks"] if t["id"]==prefix)
        st.header(f'タスク {task["id"]}: {task["title"]}',anchor=False)
        stats_html(prefix,True); question_actions(prefix)
        st.subheader("スキル",anchor=False)
        with st.container(key="hierarchy"):
            for skill in task["skills"]: hierarchy_row(skill)

def question_number(q):
    return f'スキル {q["skill"]} · #{q["number"]}'

def question_preview(q):
    # Keep tables compact; the complete question is on the linked skill page.
    body=" ".join(q["body"].split())
    return body if len(body)<=120 else body[:120]+"…"


def skill_name(ident):
    if ident not in SKILLS:
        return ident or "—"
    item = SKILLS[ident]
    return grade1.label(item) if is_eiken else f'{ident} · {item["title"]}'


def question_table(rows, name):
    widths=[.6,1.6,1.6,2.1,.75,4]
    with st.container(key=f"qtable-{name}"):
        with st.container(key=f"qtable-header-{name}"):
            for column,label in zip(st.columns(widths,gap="small",wrap=False),
                                    ui(("#","回答日時","作成日時","スキル","問題#","問題文"),
                                       ("#","Answered","Created","Task","No.","Prompt"))):
                column.markdown(f"**{label}**")
        for q in rows:
            with st.container(key=f'qtable-row-{q["id"]}'):
                arrow,answered,created,skill_col,number,preview=st.columns(
                    widths,gap="small",vertical_alignment="center",wrap=False)
                with arrow:
                    link("Study","→",q["skill"],q["id"],width="stretch",
                         help=ui(f'{q["skill"]} · #{q["number"]} を開く',f'Open prompt #{q["number"]}'))
                answered.markdown(timestamp(q["answered_at"]) if q["answered_at"] else "—")
                created.markdown(timestamp(q["created"]))
                skill_col.markdown(skill_name(q["skill"]))
                number.markdown(f'#{q["number"]}')
                preview.text(question_preview(q))


def skill_questions(prefix):
    questions=store.questions(prefix)
    if not questions:
        st.caption("このスキルにはまだ保存済みの問題がありません。")
        return
    # A history/bookmark link may identify one question. Show it first while
    # retaining the entire skill's questions, forms, and prior answers here.
    if question_id:
        questions.sort(key=lambda q:q["id"]!=question_id)
    with st.container(key="skill_question_list"):
        for q in questions:
            render_question(q)

def render_attempt(attempt, number, older=False):
    with st.container(border=True,key=f'attempt-pane-{attempt["id"]}'):
        left,right=st.columns([3,1])
        left.markdown(f"**解答 #{number}**")
        left.caption(timestamp(attempt["created"])+" JST")
        right.metric("得点",f'{attempt["score"]}/100')
        st.write(attempt["answer"])
        e=attempt["evaluation"]
        st.markdown("**AI の講評**"); st.write(e["feedback"])
        def rubric_details():
            for label,max_points in RUBRIC.items():
                points=e["scores"][label]
                st.progress(points/max_points,text=f"{RUBRIC_LABELS[label]}: {points}/{max_points}")
            st.write(e["example_answer"])
            st.caption(f'採点モデル：{attempt["provider"]} / {attempt["model"]}')
        if older:
            rubric_details()
        else:
            with st.expander("採点内訳・模範解答",icon=":material/analytics:"):
                rubric_details()

def questions_page():
    prefix=scope
    if prefix and not is_eiken:
        breadcrumb(prefix)
    if is_eiken and prefix in grade1.AREAS:
        available=[q for q in store.question_rows() if SKILLS[q["skill"]]["area"] == prefix]
    else:
        available=store.question_rows(prefix)
    if not available:
        st.info(ui("この範囲に保存済みの問題はありません。","No saved prompts yet."))
        link("Study",ui("学習","Practice"),prefix)
        return
    page_size=20
    total_pages=(len(available)+page_size-1)//page_size
    # Keep older history URLs with a question ID useful: open its list page.
    default_page=next((i//page_size+1 for i,q in enumerate(available) if q["id"]==question_id),1)
    try:
        current_page=int(st.query_params.get("p",str(default_page)))
    except ValueError:
        current_page=default_page
    current_page=max(1,min(current_page,total_pages))
    start=(current_page-1)*page_size
    end=min(start+page_size,len(available))

    def change_page(number):
        st.query_params["p"]=str(number)
        if "q" in st.query_params:
            del st.query_params["q"]
        st.rerun()

    if total_pages>1:
        with st.container(horizontal=True,vertical_alignment="center",gap="small",key="history_pagination"):
            if st.button(ui("前へ","Previous"),key="history-prev",icon=":material/chevron_left:",
                         disabled=current_page==1):
                change_page(current_page-1)
            st.caption(f"{start+1}–{end} / {len(available)}" + ui(" 件","") + f"  ·  {current_page}/{total_pages}")
            if st.button(ui("次へ","Next"),key="history-next",icon=":material/chevron_right:",
                         disabled=current_page==total_pages):
                change_page(current_page+1)
    question_table(available[start:end],"history")


def legacy_answer_redirect():
    # Old /answer links still work, but there is no separate answering UI.
    q=store.get_question(question_id) if question_id else None
    go("Study",q["skill"] if q else scope,q["id"] if q else None)

def bookmark_button(q):
    state="on" if q["bookmarked"] else "off"
    icon=":material/bookmark:"
    help_text=ui("ブックマークを解除","Remove bookmark") if q["bookmarked"] else ui("ブックマークに追加","Add bookmark")
    with st.container(horizontal=True,width="content",horizontal_alignment="right",key=f'bookmark-{state}-{q["id"]}'):
        if st.button("",icon=icon,help=help_text,type="tertiary",key=f'bookmark-{q["id"]}'):
            store.bookmark(q["id"],not q["bookmarked"])
            st.rerun()

def delete_panel(q, busy):
    with st.expander(ui("削除","Delete"),key=f'delete-panel-{q["id"]}',icon=":material/delete_outline:"):
        st.warning(ui("この問題とすべての解答・採点結果・ブックマークを削除します。元に戻せません。",
                      "Permanently delete this prompt, all responses, reviews and its bookmark."))
        confirmed=st.checkbox(ui("確認しました","Confirm deletion"),key=f'confirm-{q["id"]}')
        if st.button(ui("削除","Delete"),icon=":material/delete_outline:",disabled=busy or not confirmed,key=f'delete-{q["id"]}'):
            try:
                store.delete_question(q["id"])
            except (OSError,ValueError):
                st.error(ui("削除できませんでした。保存領域を確認してください。","Deletion failed. Check file permissions."))
            else:
                if question_id==q["id"] and "q" in st.query_params:
                    del st.query_params["q"]
                st.rerun()


def render_question(q):
    skill=SKILLS[q["skill"]]
    with st.container(border=True,key=f'question-pane-{q["id"]}'):
        with st.container(horizontal=True,wrap=False,gap="small",key=f'question-heading-{q["id"]}'):
            with st.container(width="stretch"):
                st.subheader(question_number(q),anchor=False)
                st.caption(f'{timestamp(q["created"])} JST · {skill["title"]} · 難易度：{difficulty_label(q.get("difficulty"))}')
            bookmark_button(q)
        st.write(q["body"])
        st.caption("生成元：サンプル問題" if q["provider"]=="Sample" else f'生成モデル：{q["provider"]} / {q["model"]}')
        notice_key=f'graded-{q["id"]}'
        answer_key=f'answer-text-{q["id"]}'
        ident=q["id"]
        busy=ident in grades
        failure=s.pop(f"failed-{ident}",None)
        if busy:
            s[answer_key]=grades[ident][1]
        elif failure:
            s[answer_key]=failure[0]
        elif notice_key in s:
            s[answer_key]=""
        with st.form(f'answer-{ident}',clear_on_submit=False,border=False):
            answer=st.text_area("解答",height=132,max_chars=20000,placeholder="設計とその理由を説明してください。",
                                key=answer_key,disabled=busy)
            submit=st.form_submit_button("AI による採点",type="primary",icon=":material/check_circle:",disabled=busy)
        if failure:
            st.error(failure[1]+" 解答はそのまま再送信できます。詳細は Logs を確認してください。")
            link("Logs","Logs",icon=":material/receipt_long:")
        if notice_key in s:
            st.success(f"解答を保存しました。得点：{s.pop(notice_key)}/100.")
        if submit and not busy:
            if not answer.strip():
                st.warning("解答を入力してください。")
            else:
                future=submit_grade(store,q,answer,prefs["evaluator_provider"],prefs["evaluator_model"],key_from(s.nano_key))
                grades[ident]=(future,answer)
                st.rerun()
        st.subheader("解答履歴",anchor=False)
        attempts=store.attempts(q["id"])
        if not attempts: st.caption("解答履歴はありません。最初の解答を入力してください。")
        for i,a in enumerate(attempts):
            number=len(attempts)-i
            if i==0: render_attempt(a,number)
            else:
                with st.expander(f'解答 #{number} · {timestamp(a["created"])} · {a["score"]}/100'):
                    render_attempt(a,number,older=True)
        delete_panel(q, busy)

def bookmarks_page():
    st.header(ui("ブックマーク","Bookmarks"),anchor=False)
    questions=store.question_rows(bookmarked=True)
    if not questions:
        st.info(ui("ブックマークした問題をここから復習できます。","Bookmark a prompt to revisit it here."))
        return
    question_table(questions,"bookmarks")


def activity_page():
    st.header(ui("活動履歴","Activity"),anchor=False)
    today=datetime.now(JST).date()
    try:
        selected=date.fromisoformat(st.query_params.get("month",today.strftime("%Y-%m"))+"-01")
    except ValueError:
        selected=today.replace(day=1)

    def change_month(delta):
        index=(selected.year-1)*12+selected.month-1+delta
        year,month=divmod(index,12)
        st.query_params["month"]=f"{year+1:04d}-{month+1:02d}"
        st.rerun()

    counts=store.daily_answer_counts(selected.year,selected.month)
    month_title=ui(f"{selected.year}年{selected.month}月",selected.strftime("%B %Y"))
    with st.container(horizontal=True,vertical_alignment="center",gap="small",key="activity_month_nav"):
        if st.button("‹",key="activity-prev",help=ui("前月","Previous month"),disabled=selected==date.min):
            change_month(-1)
        st.subheader(month_title,anchor=False,width="content")
        if st.button("›",key="activity-next",help=ui("翌月","Next month"),disabled=selected==date(9999,12,1)):
            change_month(1)
    st.caption(ui(f"月間回答数：{sum(counts.values())} 件　·　学習日数：{len(counts)} 日（JST）",
                  f"Attempts {sum(counts.values())} · Days practiced {len(counts)} (JST)"))
    weekdays=ui(("日","月","火","水","木","金","土"),("Sun","Mon","Tue","Wed","Thu","Fri","Sat"))
    header="".join(f'<th scope="col">{day}</th>' for day in weekdays)
    weeks=[]
    for week in calendar.Calendar(firstweekday=6).monthdayscalendar(selected.year,selected.month):
        cells=[]
        for day in week:
            if day==0:
                cells.append('<td class="activity-empty"></td>')
                continue
            count=counts.get(day,0)
            cell_date=selected.replace(day=day)
            classes="activity-day"+(" activity-answered" if count else "")+(" activity-today" if cell_date==today else "")
            label=ui(f"{cell_date.isoformat()}：回答 {count} 件", f"{cell_date.isoformat()} · {count} attempts")
            cells.append(f'<td class="{classes}" aria-label="{label}" data-date="{cell_date.isoformat()}">'
                         f'<div class="activity-day-number">{day}</div>'
                         f'<div class="activity-count">{count}</div></td>')
        weeks.append("<tr>"+"".join(cells)+"</tr>")
    st.markdown(f'<table class="prepfox-activity-calendar" aria-label="{month_title}{ui("の回答数"," attempts")}">'
                f'<thead><tr>{header}</tr></thead><tbody>{"".join(weeks)}</tbody></table>',unsafe_allow_html=True)


def logs_page():
    st.header("Logs",anchor=False)
    st.caption(ui("AI の問題生成・採点の実行記録。日時は日本標準時です。解答本文・AI の応答本文・API キーは記録しません。",
                  "AI requests in JST. Prompts, answers and API keys are excluded."))
    a,b=st.columns(2)
    operations = ["all", "grading", "generation"] + (["study_help"] if is_eiken else [])
    operation=a.selectbox(ui("処理","Operation"),operations,
                          format_func=lambda value:value.replace("_"," ").title() if is_eiken else {"all":"すべて","grading":"AI による採点","generation":"問題生成"}[value],
                          key="logs-operation")
    status=b.selectbox(ui("ステータス","Status"),["all","error","retry","success","started"],
                       format_func=lambda value:value.title() if is_eiken else {"all":"すべて","error":"エラー","retry":"再試行","success":"成功","started":"開始"}[value],
                       key="logs-status")
    try:
        records=read_logs(exam)
    except OSError:
        st.error(ui("ログを読み取れません。保存領域の権限を確認してください。","Cannot read logs. Check file permissions."))
        return
    entries=[record for record in records if (operation=="all" or record.get("operation")==operation)
             and (status=="all" or record.get("status")==status)]
    if not entries:
        st.info(ui("該当するログはありません。","No matching requests."))
        return
    questions={q["id"]:q for q in store.questions()}
    rows=[]
    for record in entries:
        question=questions.get(record.get("question_id"))
        if question:
            record.update(skill_id=question["skill"],question_number=question["number"])
        skill_id=record.get("skill_id")
        skill_label=skill_name(skill_id)
        number=record.get("question_number")
        try:
            created=timestamp(record["created"])
        except (ValueError,TypeError):
            created="—"
        rows.append({"日時 (JST)":created,"スキル":skill_label,"問題#":f"#{number}" if number else "—",
                     "処理":record.get("operation",""),
                     "ステータス":record.get("status",""),"プロバイダー":record.get("provider",""),
                     "モデル":record.get("model",""),
                     "問題 ID":record.get("question_id",""),"試行":record.get("attempt"),
                     "処理時間 (ms)":record.get("duration_ms"),"エラーコード":record.get("code",""),
                     "詳細":", ".join(f"{field}={record[field]}" for field in
                                      ("response_chars","json_line","json_column","http_status","exit_code","finish_reason") if field in record),
                     "リクエスト ID":record.get("request_id","")})
    if is_eiken:
        headings = ("Time (JST)", "Task", "No.", "Operation", "Status", "Provider", "Model", "Prompt ID",
                    "Attempt", "Duration (ms)", "Error code", "Details", "Request ID")
        rows = [dict(zip(headings, row.values(), strict=True)) for row in rows]
    st.dataframe(rows,hide_index=True,width="stretch")
    st.download_button(ui("ログをエクスポート","Export logs"),data="".join(json.dumps(row,ensure_ascii=False)+"\n" for row in entries),
                       file_name=ui("prepfox-ai.jsonl","prepfox-eiken-ai.jsonl"),mime="application/x-ndjson",icon=":material/download:")

def settings_page():
    st.header(ui("設定","Settings"),anchor=False)
    if is_eiken:
        st.caption("Grade 1 · Your model choices here apply only to EIKEN.")
        values={}
    else:
        st.subheader("問題の難易度",anchor=False)
        selected_difficulty=st.radio("難易度", list(DIFFICULTIES), index=list(DIFFICULTIES).index(prefs["difficulty"]),
                                     format_func=difficulty_label, horizontal=True, key="difficulty")
        st.caption(DIFFICULTIES[selected_difficulty][1])
        st.caption("保存後に生成する新しい問題に適用します。保存済みの問題や採点基準は変更しません。")
        values={"difficulty":selected_difficulty}
    with st.expander(ui("AI 接続・認証","AI connection"),icon=":material/key:"):
        st.caption(ui("ChatGPT はサーバー上の Codex CLI を利用します。必要に応じて codex login を実行してください。","ChatGPT uses Codex CLI. Run codex login on the server to sign in."))
        st.text_input(ui("NanoGPT API キー（セッションのみ）","NanoGPT API key (this session only)"),type="password",key="nano_input",
                      value=s.nano_key,on_change=lambda: setattr(s,"nano_key",s.nano_input))
        if key_from(s.nano_key): st.caption(ui("API キーを利用できます。study.json には保存しません。","API key available. Keys are excluded from study files."))
        else: st.caption(ui("環境変数 NANOGPT_API_KEY でも設定できます。","You can also set NANOGPT_API_KEY on the server."))
        for provider,cat_key,col in zip(PROVIDERS,["catalog_chat","catalog_nano"],st.columns(2)):
            if col.button(ui(f"{provider} モデル一覧を更新",f"Refresh {provider} models"),key=f"refresh-{provider}",icon=":material/refresh:",use_container_width=True):
                try:
                    with st.spinner(ui("モデル一覧を取得中…","Looking up models…")): s[cat_key]=catalog(provider,key_from(s.nano_key))
                    st.success(ui(f'{len(s[cat_key])} 件のモデルを取得しました。利用可否はモデルごとに異なります。',f"Found {len(s[cat_key])} models."))
                except ProviderError as exc: st.error(eiken.error_message(exc) if is_eiken else str(exc))
    for (role,title),col in zip([("writer",ui("問題生成モデル","Prompt generation")),("evaluator",ui("採点モデル","Writing review and study help"))],st.columns(2)):
        with col:
            st.subheader(title,anchor=False)
            provider=st.selectbox(ui("AI プロバイダー","AI provider"),PROVIDERS,index=PROVIDERS.index(prefs[f"{role}_provider"]),key=ui(f"{role}-provider",f"eiken-{role}-provider"))
            models=list(s.catalog_chat if provider=="ChatGPT" else s.catalog_nano)
            default=prefs[f"{role}_model"] if provider==prefs[f"{role}_provider"] else models[0]
            if default not in models: models.insert(0,default)
            model=st.selectbox(ui("モデル","Model"),models,index=models.index(default),key=ui(f"{role}-{provider}-model",f"eiken-{role}-{provider}-model"))
            values[f"{role}_provider"]=provider; values[f"{role}_model"]=model
    if st.button(ui("設定を保存","Save settings"),type="primary",icon=":material/save:"):
        store.save_settings(values); st.success(ui("設定を保存しました。","Settings saved."))
    with st.expander(ui("学習データ","Practice data"),icon=":material/folder:"):
        if is_eiken:
            st.caption("Prompts, bookmarks, reviews and settings are stored separately in eiken-grade1.json.")
        else:
            st.caption("問題、ブックマーク、解答履歴、設定はサーバー上の JSON テキストファイルに保存します。データベースは使用しません。")
            st.caption("保存先：.prepfox/study.json。公開 GitHub リポジトリには学習データや API キーを送信しません。")
        st.download_button(ui("学習データをエクスポート","Export practice data"),data=store.export(),file_name=ui("prepfox-study.json","prepfox-eiken-grade1.json"),mime="application/json",icon=":material/download:")
    st.subheader("Private GitHub backup", anchor=False)
    st.caption("AWS and EIKEN · PrepFox-Data · backups branch")
    st.text(backup.status(store.path.parent))
    st.caption("Only saved practice and model settings are backed up. Drafts, audio and logs stay local.")
    if st.button("Refresh backup status", key="refresh-backup", icon=":material/refresh:"):
        st.rerun()

pages={
    "Study":st.Page(study,title=ui("学習","Practice"),default=True),
    "Questions":st.Page(questions_page,title=ui("履歴","History"),url_path="questions"),
    "LegacyAnswer":st.Page(legacy_answer_redirect,title=ui("回答","Answer"),url_path="answer",visibility="hidden"),
    "Bookmarks":st.Page(bookmarks_page,title=ui("ブックマーク","Bookmarks"),url_path="bookmarks"),
    "Activity":st.Page(activity_page,title=ui("活動履歴","Activity"),url_path="activity"),
    "Logs":st.Page(logs_page,title="Logs",url_path="logs"),
    "Settings":st.Page(settings_page,title=ui("設定","Settings"),url_path="settings"),
}
page=st.navigation(list(pages.values()),position="hidden")
with st.container(key="top_nav"):
    with st.container(horizontal=True,vertical_alignment="center",gap="small"):
        with st.container(key="brand",width="content"):
            link("Study","🦊 PrepFox")
        with st.container(key="exam_title"):
            st.markdown(f'<div class="prepfox-exam">{escape(EXAM_TITLE)}</div>',unsafe_allow_html=True)
        selected_exam = st.segmented_control(
            "Exam", ["aws", "eiken"], default=exam, required=True,
            format_func={"aws":"AWS SAP-C03", "eiken":"EIKEN Grade 1"}.get,
            label_visibility="collapsed", key=f"exam-switch-{exam}", size="small")
        if selected_exam != exam:
            s.preferred_exam = selected_exam
            s.save_exam_preference = True
            st.switch_page(pages["Study"], query_params={"exam":"eiken"} if selected_exam == "eiken" else {})
    with st.container(horizontal=True,gap="small",vertical_alignment="center",key="nav_links"):
        for name,label,icon in (("Study",ui("学習","Practice"),"menu_book"),("Questions",ui("履歴","History"),"history"),
                                ("Bookmarks",ui(f"ブックマーク ({bookmark_count})", f"Bookmarks ({bookmark_count})"),"bookmark_border"),
                                ("Activity",ui("活動履歴","Activity"),"calendar_month"),("Logs","Logs","receipt_long"),("Settings",ui("設定","Settings"),"settings")):
            active=page==pages[name]
            with st.container(width="content",key=f'nav-{"active" if active else "idle"}-{name}'):
                link(name,label,icon=f":material/{icon}:")
# Clear the completed batch message on the next user-initiated page render.
work.pop("batch_status",None)
# Snapshot before rendering so a save during the render triggers the next refresh.
if page in (pages["Questions"],pages["Logs"]):
    batch=work.get("generation_job")
    work["last_list_save"]=batch.saved[-1][1] if batch and batch.saved else None
if "generation_job" in work or grades or study_jobs:
    background_status()
if "generation_notice" in work:
    notice=work.pop("generation_notice")
    if is_eiken and notice[0] == "success":
        st.toast(notice[1], icon=":material/check_circle:")
    else:
        getattr(st,notice[0])(notice[1])
    for i,(skill,ident) in enumerate(notice[2],1):
        link("Study",ui(f"問題 {i} · {SKILLS[skill]['title']}",f"Open {SKILLS[skill]['title'].lower()}"),skill,ident)
page.run()
guide=eiken.GUIDE if is_eiken else EXAM_URL
if scope and not is_eiken:
    if scope in SKILLS: guide=SKILLS[scope]["url"]
    else:
        domain=next(d for d in DOMAINS if d["id"]==scope.split(".")[0])
        guide=domain["url"] if "." not in scope else next(t for t in domain["tasks"] if t["id"]==scope)["url"]
st.markdown('<hr class="prepfox-footer-rule">',unsafe_allow_html=True)
if is_eiken:
    st.markdown(f"[:material/open_in_new: EIKEN Grade 1 guide]({guide})")
    st.caption("PrepFox · Original practice material. Scores are unofficial and do not predict a CSE score.")
else:
    st.markdown(f"[:material/open_in_new: AWS 公式試験ガイド]({guide})")
    st.caption("PrepFox v0.9.3 · 独立した学習ツールです。AI の採点は AWS 公式試験の得点ではありません。")

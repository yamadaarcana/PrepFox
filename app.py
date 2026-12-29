"""PrepFox Streamlit dashboard."""
import random
from html import escape
import streamlit as st
from learning import RUBRIC, RUBRIC_LABELS, evaluate
from generation import GenerationJob
from concurrent.futures import CancelledError
from difficulty import DIFFICULTIES, difficulty_label
from providers import CODEX_MODELS, NANO_MODELS, PROVIDERS, ProviderError, catalog, key_from
from store import Store, timestamp
from syllabus import DOMAINS, SKILLS, EXAM_URL, skill_ids

st.set_page_config(page_title="PrepFox", page_icon="🦊", layout="wide")
# Keep the layout dense without removing study information.
st.markdown("""<style>
.block-container {max-width: 1100px; padding-top: .8rem; padding-bottom: 1.5rem;}
[data-testid="stHeader"] {display: none;}
[data-testid="stVerticalBlock"] {gap: .55rem;}
[data-testid="stHorizontalBlock"] {gap: .65rem;}
[data-testid="stMetricValue"] {font-size: 1.23rem;}
[data-testid="stMetricLabel"], [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p {
  font-size: .76rem !important; line-height: 1.5;
}
[data-testid="stVerticalBlockBorderWrapper"] > div {padding: .6rem .75rem;}
[data-testid="stProgress"] p {font-size: .76rem !important;}
.prepfox-stats {display:flex; flex-wrap:wrap; align-items:center; gap:.2rem 1.2rem; font-size:.72rem; line-height:1.35; color:#A7B0BF;}
.prepfox-stats b {color:#E9EDF3; font-size:.77rem; font-weight:600; margin-left:.3rem;}
.prepfox-stats-pane {border:1px solid #384151; border-radius:.4rem; padding:.35rem .65rem;}
.prepfox-coverage {display:flex; align-items:center; gap:.65rem; margin-top:.32rem; color:#A7B0BF; font-size:.72rem; line-height:1.35;}
.prepfox-coverage span {white-space:nowrap;}
.prepfox-coverage progress {appearance:none; border:0; height:.34rem; flex:1; min-width:0; border-radius:1rem; background:#384151; accent-color:#F39A56; overflow:hidden;}
.prepfox-coverage progress::-webkit-progress-bar {background:#384151; border-radius:1rem;}
.prepfox-coverage progress::-webkit-progress-value {background:#F39A56; border-radius:1rem;}
.prepfox-coverage progress::-moz-progress-bar {background:#F39A56; border-radius:1rem;}
.prepfox-row-stats {gap:.2rem .65rem; justify-content:flex-end;}
.prepfox-row-stats span {white-space:nowrap;}
.st-key-breadcrumbs [data-testid="stPageLink-NavLink"] {background:transparent !important; padding:0; margin:0;}
.st-key-breadcrumbs [data-testid="stPageLink-NavLink"] p {font-size:.76rem; color:#F39A56; font-weight:500;}
.st-key-breadcrumbs [data-testid="stPageLink-NavLink"] span {white-space:normal; display:block;}
.st-key-breadcrumbs [data-testid="stPageLink-NavLink"]:hover {text-decoration:underline;}
[class*="st-key-bookmark-on-"] button, [class*="st-key-bookmark-on-"] button span {color:#F39A56 !important;}
[class*="st-key-bookmark-off-"] button, [class*="st-key-bookmark-off-"] button span {color:#A7B0BF !important;}
[class*="st-key-bookmark-on-"] button, [class*="st-key-bookmark-off-"] button {min-width:2rem; padding:.15rem .3rem;}
[class*="st-key-bookmark-on-"] button span[data-testid="stIconMaterial"] {font-variation-settings:"FILL" 1;}
.st-key-breadcrumbs [data-testid="stMarkdownContainer"] p {font-size:.76rem; color:#A7B0BF;}
.st-key-bookmark_list [data-testid="stPageLink-NavLink"] {padding:.15rem 0; background:transparent !important;}
.st-key-bookmark_list [data-testid="stPageLink-NavLink"] span, .st-key-history_preview [data-testid="stPageLink-NavLink"] span {white-space:normal; display:block;}
.st-key-bookmark_list [data-testid="stPageLink-NavLink"] p, .st-key-history_preview [data-testid="stPageLink-NavLink"] p {font-size:.95rem; color:#F39A56;}
@media (max-width: 640px) {.prepfox-row-stats {justify-content:flex-start;}}

h1 {font-size: 1.55rem !important; padding: .1rem 0 !important;}
h2 {font-size: 1.18rem !important; padding: .1rem 0 !important;}
h3 {font-size: 1.05rem !important; padding: .1rem 0 !important;}
p {margin-bottom: .35rem !important;}
[data-testid="stMarkdownContainer"] p:last-child {margin-bottom: 0 !important;}
/* The keyed block lives inside an element wrapper on Streamlit 1.69. */
.st-key-top_nav, [data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"]:has(> .st-key-top_nav),
[data-testid="stVerticalBlock"] > [data-testid="stLayoutWrapper"]:has(> [data-testid="stLayoutWrapper"] > .st-key-top_nav) {
  position: sticky; top: 0; z-index: 20; background: var(--background-color, #0E1117);
}
.st-key-top_nav {padding: .55rem 0 .45rem; border-bottom: 1px solid #384151;}
.st-key-top_nav [data-testid="stPageLink-NavLink"], .st-key-hierarchy [data-testid="stPageLink-NavLink"] {
  background: transparent !important; padding: 0; margin: 0; border-radius: 0;
}
.st-key-top_nav [data-testid="stPageLink-NavLink"]:hover, .st-key-hierarchy [data-testid="stPageLink-NavLink"]:hover {
  text-decoration: underline !important;
}
.st-key-top_nav [data-testid="stPageLink-NavLink"]:focus-visible, .st-key-hierarchy [data-testid="stPageLink-NavLink"]:focus-visible {
  outline: 2px solid #F39A56; outline-offset: 3px;
}
.st-key-top_nav [data-testid="stPageLink-NavLink"] p {font-size: .9rem; white-space: nowrap;}
.st-key-brand [data-testid="stPageLink-NavLink"] p {font-size: 1.4rem; font-weight: 700;}
.prepfox-exam {font-size: .79rem; color: #A7B0BF; line-height: 1.4;}
.st-key-hierarchy [data-testid="stPageLink-NavLink"] span {white-space: normal; display: block;}
.st-key-hierarchy [data-testid="stPageLink-NavLink"] p {font-size: .96rem; color: #F39A56; font-weight: 600;}
.st-key-hierarchy [data-testid="stPageLink-NavLink"] {width: 100%;}
@media (max-width: 640px) {
  .block-container {padding: .4rem .8rem 1rem;}
  [data-testid="stHorizontalBlock"] {gap: .4rem;}
  .prepfox-exam {font-size: .72rem;}
}
</style>""", unsafe_allow_html=True)
try:
    store=Store()
except (OSError, ValueError):
    st.error("学習データを開けません。JSON ファイルの権限と形式を確認し、必要に応じてバックアップを復元してください。")
    st.stop()

s=st.session_state
for key,value in {"nano_key":"","catalog_chat":list(CODEX_MODELS),"catalog_nano":list(NANO_MODELS)}.items():
    if key not in s: s[key]=value
prefs=store.settings()
bookmark_count=len(store.questions(bookmarked=True))
EXAM_TITLE="AWS 認定ソリューションアーキテクト – プロフェッショナル（SAP-C03）"
raw_scope=st.query_params.get("scope","")
scope=raw_scope if raw_scope in SKILLS or (raw_scope and skill_ids(raw_scope)) else ""
question_id=st.query_params.get("q","")

def route_params(scope="", question_id=None):
    return {**({"scope":scope} if scope else {}), **({"q":question_id} if question_id else {})}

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
    with st.container(horizontal=True,gap="small",key="breadcrumbs",vertical_alignment="center",wrap=True):
        link("Study","学習")
        for i,item in enumerate(trail):
            st.markdown("/",width="content")
            crumb=f'{item["id"]} · {item["title"]}'
            if i<len(trail)-1:
                link("Study",crumb,item["id"])
            else:
                st.markdown(crumb,width="content")

def create_question(prefix):
    ids=skill_ids(prefix)
    if not ids:
        st.warning("この範囲にスキルがありません。"); return
    existing=store.questions(prefix)
    counts={i:0 for i in ids}
    for q in existing:
        if q["skill"] in counts: counts[q["skill"]]+=1
    skill=SKILLS[random.choice([i for i,n in counts.items() if n==min(counts.values())])]
    payload={"skill":skill,"provider":prefs["writer_provider"],"model":prefs["writer_model"],
             "key":key_from(s.nano_key),"previous":[q["body"] for q in store.questions(skill["id"])][:10],
             "difficulty":prefs["difficulty"]}
    s.pop("generation_notice",None)
    s.generation_job=GenerationJob(payload,prefix)
    st.rerun()

def question_actions(prefix):
    if st.button(f"問題を生成（{difficulty_label(prefs['difficulty'])}）",key=f"gen-{prefix}",
                 type="primary",disabled="generation_job" in s):
        create_question(prefix)

@st.fragment(run_every=.5)
def generation_status():
    job=s.get("generation_job")
    if not job:
        return
    with st.container(border=True):
        a,b=st.columns([5,1.4],vertical_alignment="center")
        a.caption(f"{job.model} で問題を生成中…")
        if b.button("生成を停止",key="cancel-generation",use_container_width=True):
            job.cancel()
            s.pop("generation_job",None)
            s.generation_notice=("info","問題生成を停止しました。新しい問題は保存されていません。")
            st.rerun()
    if not job.done:
        return
    # The worker cannot write the store. Check cancellation before committing.
    s.pop("generation_job",None)
    try:
        body,reference=job.result()
        ident=store.add_question(job.skill_id,body,reference,job.provider,job.model,job.difficulty)
    except CancelledError:
        s.generation_notice=("info","問題生成を停止しました。新しい問題は保存されていません。")
    except (ProviderError,OSError,ValueError) as exc:
        s.generation_notice=("error",str(exc) if isinstance(exc,ProviderError) else "問題の生成または保存に失敗しました。")
    else:
        if page==pages["Study"] and scope==job.scope:
            go("Study",job.skill_id,ident)
        s.generation_notice=("success","問題を生成しました。",job.skill_id,ident)
    st.rerun()

def hierarchy_row(item):
    with st.container(border=True):
        left,right=st.columns([6,3],vertical_alignment="center")
        with left:
            label=f'{item["id"]} · {item["title"]}'
            link("Study",label,item["id"],width="stretch")
            st.caption(item["description"] + (f'（出題比率 {item["weight"]}%）' if "weight" in item else ""))
        with right:
            stats_html(item["id"])

def study():
    prefix=scope
    breadcrumb(prefix)
    if not prefix:
        stats_html("",True); question_actions("")
        with st.container(key="hierarchy"):
            for d in DOMAINS: hierarchy_row(d)
    elif prefix in SKILLS:
        skill=SKILLS[prefix]
        st.header(f'スキル {prefix}: {skill["title"]}')
        stats_html(prefix,True); question_actions(prefix)
        skill_questions(prefix)
    elif "." not in prefix:
        domain=next(d for d in DOMAINS if d["id"]==prefix)
        st.header(f'分野 {domain["id"]}: {domain["title"]}')
        stats_html(prefix,True); question_actions(prefix)
        st.subheader("タスク")
        with st.container(key="hierarchy"):
            for task in domain["tasks"]: hierarchy_row(task)
    else:
        domain=next(d for d in DOMAINS if d["id"]==prefix.split(".")[0])
        task=next(t for t in domain["tasks"] if t["id"]==prefix)
        st.header(f'タスク {task["id"]}: {task["title"]}')
        stats_html(prefix,True); question_actions(prefix)
        st.subheader("スキル")
        with st.container(key="hierarchy"):
            for skill in task["skills"]: hierarchy_row(skill)

def question_number(q):
    return f'スキル {q["skill"]} · 問題 #{q["number"]}'

def question_title(q):
    # Short title from the scenario; persisted IDs and answer records stay unchanged.
    body=" ".join(q["body"].split())
    short=body if len(body)<=60 else body[:60]+"…"
    return f'{question_number(q)} · {short}'

def question_label(q):
    return f'{timestamp(q["created"])} · {question_title(q)}'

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
    with st.container(border=True):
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
            with st.expander("採点内訳・模範解答"):
                rubric_details()

def questions_page():
    prefix=scope
    if prefix:
        breadcrumb(prefix)
    available=store.questions(prefix)
    if not available:
        st.info("この範囲に保存済みの問題はありません。")
        link("Study","学習",prefix)
        return
    ids=[q["id"] for q in available]
    lookup={q["id"]:q for q in available}
    selected=st.selectbox("問題一覧",ids,index=ids.index(question_id) if question_id in ids else None,
                          placeholder="問題を選択",format_func=lambda i:question_label(lookup[i]),
                          key=f"history-select-{prefix}",filter_mode=None)
    if selected is None:
        return
    q=lookup[selected]
    attempts=store.attempts(q["id"])
    with st.container(border=True,key="history_preview"):
        link("Study",question_title(q),q["skill"],q["id"],width="stretch")
        st.caption(f'{timestamp(q["created"])} JST · {SKILLS[q["skill"]]["title"]} · 難易度：{difficulty_label(q.get("difficulty"))}')
        st.write(q["body"])
        if attempts:
            latest=attempts[0]
            st.caption(f'回答数 {len(attempts)} · 最新得点 {latest["score"]}/100 · {timestamp(latest["created"])} JST')
        else:
            st.caption("未回答")

def legacy_answer_redirect():
    # Old /answer links still work, but there is no separate answering UI.
    q=store.get_question(question_id) if question_id else None
    go("Study",q["skill"] if q else scope,q["id"] if q else None)

def render_question(q):
    skill=SKILLS[q["skill"]]
    with st.container(border=True,key=f'question-pane-{q["id"]}'):
        a,b=st.columns([12,1],vertical_alignment="top")
        a.subheader(question_title(q))
        a.caption(f'{timestamp(q["created"])} JST')
        a.caption(f'スキル {skill["id"]} · {skill["title"]} · 難易度：{difficulty_label(q.get("difficulty"))}')
        with b:
            state="on" if q["bookmarked"] else "off"
            icon=":material/bookmark:" if q["bookmarked"] else ":material/bookmark_border:"
            help_text="ブックマークを解除" if q["bookmarked"] else "ブックマークに追加"
            with st.container(horizontal=True,horizontal_alignment="right",key=f'bookmark-{state}-{q["id"]}'):
                if st.button("",icon=icon,help=help_text,type="tertiary",key=f'bookmark-{q["id"]}'):
                    store.bookmark(q["id"],not q["bookmarked"])
                    st.rerun()
        st.write(q["body"])
        st.caption("生成元：サンプル問題" if q["provider"]=="Sample" else f'生成モデル：{q["provider"]} / {q["model"]}')
        with st.form(f'answer-{q["id"]}',clear_on_submit=False):
            answer=st.text_area("解答",height=132,max_chars=20000,placeholder="設計とその理由を説明してください。",key=f'answer-text-{q["id"]}')
            submit=st.form_submit_button("AI による採点",type="primary",use_container_width=True)
        notice_key=f'graded-{q["id"]}'
        if notice_key in s:
            st.success(f"解答を保存しました。得点：{s.pop(notice_key)}/100.")
        if submit:
            if not answer.strip(): st.warning("解答を入力してください。")
            else:
                provider,model=prefs["evaluator_provider"],prefs["evaluator_model"]
                try:
                    with st.spinner(f"{model} で採点中…"):
                        result=evaluate(q,answer,skill,provider,model,key_from(s.nano_key))
                        store.add_attempt(q["id"],answer,result,provider,model)
                    s[notice_key]=result["score"]
                    st.rerun()
                except (ProviderError,OSError,ValueError) as exc: st.error(str(exc) if isinstance(exc,ProviderError) else "処理に失敗しました。保存領域と設定を確認してください。")
        st.subheader("解答履歴")
        attempts=store.attempts(q["id"])
        if not attempts: st.caption("解答履歴はありません。最初の解答を入力してください。")
        for i,a in enumerate(attempts):
            number=len(attempts)-i
            if i==0: render_attempt(a,number)
            else:
                with st.expander(f'解答 #{number} · {timestamp(a["created"])} · {a["score"]}/100'):
                    render_attempt(a,number,older=True)
        with st.expander("削除"):
            st.warning("この問題とすべての解答・採点結果・ブックマークを削除します。元に戻せません。")
            confirmed=st.checkbox("確認しました",key=f'confirm-{q["id"]}')
            if st.button("削除",disabled=not confirmed,key=f'delete-{q["id"]}'):
                try:
                    store.delete_question(q["id"])
                except (OSError,ValueError):
                    st.error("削除できませんでした。保存領域を確認してください。")
                else:
                    if question_id==q["id"] and "q" in st.query_params:
                        del st.query_params["q"]
                    st.rerun()

def bookmarks_page():
    st.header("ブックマーク")
    questions=store.questions(bookmarked=True)
    if not questions:
        st.info("ブックマークした問題をここから復習できます。")
    with st.container(key="bookmark_list"):
        for q in questions:
            link("Study",question_title(q),q["skill"],q["id"],width="stretch")

def settings_page():
    st.header("設定")
    st.subheader("問題の難易度")
    selected_difficulty=st.radio("難易度", list(DIFFICULTIES), index=list(DIFFICULTIES).index(prefs["difficulty"]),
                                 format_func=difficulty_label, horizontal=True, key="difficulty")
    st.caption(DIFFICULTIES[selected_difficulty][1])
    st.caption("保存後に生成する新しい問題に適用します。保存済みの問題や採点基準は変更しません。")
    values={"difficulty":selected_difficulty}
    with st.expander("AI 接続・認証"):
        st.caption("ChatGPT はサーバー上の Codex CLI を利用します。必要に応じて codex login を実行してください。")
        st.text_input("NanoGPT API キー（セッションのみ）",type="password",key="nano_input",
                      value=s.nano_key,on_change=lambda: setattr(s,"nano_key",s.nano_input))
        if key_from(s.nano_key): st.caption("API キーを利用できます。study.json には保存しません。")
        else: st.caption("環境変数 NANOGPT_API_KEY でも設定できます。")
        for provider,cat_key,col in zip(PROVIDERS,["catalog_chat","catalog_nano"],st.columns(2)):
            if col.button(f"{provider} モデル一覧を更新",key=f"refresh-{provider}",use_container_width=True):
                try:
                    with st.spinner("モデル一覧を取得中…"): s[cat_key]=catalog(provider,key_from(s.nano_key))
                    st.success(f'{len(s[cat_key])} 件のモデルを取得しました。利用可否はモデルごとに異なります。')
                except ProviderError as exc: st.error(str(exc))
    for (role,title),col in zip([("writer","問題生成モデル"),("evaluator","採点モデル")],st.columns(2)):
        with col:
            st.subheader(title)
            provider=st.selectbox("AI プロバイダー",PROVIDERS,index=PROVIDERS.index(prefs[f"{role}_provider"]),key=f"{role}-provider")
            models=list(s.catalog_chat if provider=="ChatGPT" else s.catalog_nano)
            default=prefs[f"{role}_model"] if provider==prefs[f"{role}_provider"] else models[0]
            if default not in models: models.insert(0,default)
            model=st.selectbox("モデル",models,index=models.index(default),key=f"{role}-{provider}-model")
            values[f"{role}_provider"]=provider; values[f"{role}_model"]=model
    if st.button("設定を保存",type="primary",use_container_width=True):
        store.save_settings(values); st.success("設定を保存しました。")
    with st.expander("学習データ"):
        st.caption("問題、ブックマーク、解答履歴、設定はサーバー上の JSON テキストファイルに保存します。データベースは使用しません。")
        st.caption("保存先：.prepfox/study.json。公開 GitHub リポジトリには学習データや API キーを送信しません。")
        st.download_button("学習データをエクスポート",data=store.export(),file_name="prepfox-study.json",mime="application/json")
        st.caption("学習データの GitHub 同期は、専用の非公開保存先を設定するまで無効です。")

pages={
    "Study":st.Page(study,title="学習",default=True),
    "Questions":st.Page(questions_page,title="履歴",url_path="questions"),
    "LegacyAnswer":st.Page(legacy_answer_redirect,title="回答",url_path="answer",visibility="hidden"),
    "Bookmarks":st.Page(bookmarks_page,title="ブックマーク",url_path="bookmarks"),
    "Settings":st.Page(settings_page,title="設定",url_path="settings"),
}
page=st.navigation(list(pages.values()),position="hidden")
with st.container(key="top_nav"):
    with st.container(horizontal=True,vertical_alignment="center",gap="small"):
        with st.container(key="brand",width="content"):
            link("Study","🦊 PrepFox")
        st.markdown(f'<div class="prepfox-exam">{escape(EXAM_TITLE)}</div>',unsafe_allow_html=True)
    with st.container(horizontal=True,gap="medium",vertical_alignment="center"):
        for name,label in (("Study","学習"),("Questions","履歴"),("Bookmarks",f"ブックマーク ({bookmark_count})"),("Settings","設定")):
            link(name,f"**{label}**" if page==pages[name] else label)
if "generation_job" in s:
    generation_status()
if "generation_notice" in s:
    notice=s.pop("generation_notice")
    getattr(st,notice[0])(notice[1])
    if len(notice)>2:
        link("Study","回答",notice[2],notice[3])
page.run()
guide=EXAM_URL
if scope:
    if scope in SKILLS: guide=SKILLS[scope]["url"]
    else:
        domain=next(d for d in DOMAINS if d["id"]==scope.split(".")[0])
        guide=domain["url"] if "." not in scope else next(t for t in domain["tasks"] if t["id"]==scope)["url"]
st.divider()
st.markdown(f"[AWS 公式試験ガイド]({guide})")
st.caption("PrepFox v0.8.0 · 独立した学習ツールです。AI の採点は AWS 公式試験の得点ではありません。")

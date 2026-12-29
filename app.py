"""PrepFox Streamlit dashboard."""
import random
from html import escape
import streamlit as st
from learning import RUBRIC, RUBRIC_LABELS, generate, evaluate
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

def heading(title,description):
    st.header(title)
    st.caption(description)

def metrics(prefix):
    m=store.stats(prefix,len(skill_ids(prefix)))
    with st.container(border=True):
        a,b,c=st.columns(3)
        a.metric("習熟度", f'{m["mastery"]}%' if m["mastery"] is not None else "—")
        b.metric("問題数",m["questions"])
        c.metric("解答回数",m["attempts"])
        st.progress(m["covered"]/m["total"] if m["total"] else 0,text=f'学習済みスキル：{m["covered"]}/{m["total"]}')

def create_question(prefix):
    ids=skill_ids(prefix)
    if not ids:
        st.warning("この範囲にスキルがありません。"); return
    # Prefer skills with the fewest existing questions, choosing randomly among ties.
    existing=store.questions(prefix)
    counts={i:0 for i in ids}
    for q in existing:
        if q["skill"] in counts: counts[q["skill"]]+=1
    skill=SKILLS[random.choice([i for i,n in counts.items() if n==min(counts.values())])]
    provider,model=prefs["writer_provider"],prefs["writer_model"]
    try:
        with st.spinner(f"{model} で問題を生成中（{difficulty_label(prefs['difficulty'])}）…"):
            question,reference=generate(skill,provider,model,key_from(s.nano_key),
                                       [q["body"] for q in store.questions(skill["id"])], difficulty=prefs["difficulty"])
            ident=store.add_question(skill["id"],question,reference,provider,model,prefs["difficulty"])
    except (ProviderError,OSError,ValueError) as exc:
        st.error(str(exc) if isinstance(exc,ProviderError) else "処理に失敗しました。保存領域と設定を確認してください。"); return
    go("Questions",prefix,ident)

def question_actions(prefix):
    a,b=st.columns(2)
    if a.button(f"問題を生成（{difficulty_label(prefs['difficulty'])}）",key=f"gen-{prefix}",type="primary",use_container_width=True):
        create_question(prefix)
    saved=store.questions(prefix)
    if b.button("保存済み問題を練習",key=f"practice-{prefix}",disabled=not saved,use_container_width=True):
        go("Questions",prefix,random.choice(saved)["id"])

def hierarchy_row(item, target):
    stat=store.stats(item["id"],len(skill_ids(item["id"])))
    with st.container(border=True):
        left,score=st.columns([8,1.5],vertical_alignment="center")
        with left:
            label=f'{item["id"]} · {item["title"]}'
            if target=="skills":
                link("Questions",label,item["id"],width="stretch")
            else:
                link("Study",label,item["id"],width="stretch")
            st.caption(item["description"] + (f'（出題比率 {item["weight"]}%）' if "weight" in item else ""))
        score.caption("習熟度")
        score.markdown(f'**{stat["mastery"]}%**' if stat["mastery"] is not None else "—")

def study():
    prefix=".".join(scope.split(".")[:2])
    if not prefix:
        metrics(""); question_actions("")
        with st.container(key="hierarchy"):
            for d in DOMAINS: hierarchy_row(d,"domain")
    elif "." not in prefix:
        domain=next(d for d in DOMAINS if d["id"]==prefix)
        link("Study","← SAP-C03")
        heading(f'分野 {domain["id"]}: {domain["title"]}',domain["description"])
        metrics(prefix); question_actions(prefix)
        st.subheader("タスク")
        with st.container(key="hierarchy"):
            for task in domain["tasks"]: hierarchy_row(task,"task")
    else:
        domain=next(d for d in DOMAINS if d["id"]==prefix.split(".")[0])
        task=next(t for t in domain["tasks"] if t["id"]==prefix)
        link("Study",f'← 分野 {domain["id"]}',domain["id"])
        heading(f'タスク {task["id"]}: {task["title"]}',task["description"])
        metrics(prefix); question_actions(prefix)
        st.subheader("スキル")
        with st.container(key="hierarchy"):
            for skill in task["skills"]: hierarchy_row(skill,"skills")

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
    st.caption("SAP-C03" + (f" / {prefix}" if prefix else " / 全スキル"))
    if prefix in SKILLS:
        st.subheader(f'スキル {prefix}: {SKILLS[prefix]["title"]}')
        st.caption(SKILLS[prefix]["description"])
    question_actions(prefix)
    available=store.questions(prefix)
    if not available:
        st.info("この範囲に保存済みの問題はありません。問題を生成してください。")
        return
    ids=[q["id"] for q in available]
    lookup={q["id"]:q for q in available}
    current=question_id if question_id in ids else ids[0]
    selected=st.selectbox("問題一覧",ids,index=ids.index(current),
                          format_func=lambda i: f'{lookup[i]["skill"]} · {lookup[i]["body"][:80]}',key=f"select-{prefix}-{current}")
    if selected!=current:
        st.query_params["q"]=selected; st.rerun()
    q=store.get_question(selected)
    if q is None: st.warning("問題が見つかりません。"); return
    skill=SKILLS[q["skill"]]
    with st.container(border=True):
        a,b=st.columns([5,2])
        a.subheader(f'問題 #{q["id"][-8:]}')
        a.caption(f'スキル {skill["id"]} · {skill["title"]} · 難易度：{difficulty_label(q.get("difficulty"))}')
        if b.button("★ 保存済み" if q["bookmarked"] else "☆ ブックマーク",key=f'bookmark-{q["id"]}',use_container_width=True):
            store.bookmark(q["id"],not q["bookmarked"]); st.rerun()
        st.write(q["body"])
        st.caption("生成元：サンプル問題" if q["provider"]=="Sample" else f'生成モデル：{q["provider"]} / {q["model"]}')
        with st.form(f'answer-{q["id"]}',clear_on_submit=False):
            answer=st.text_area("解答",height=132,max_chars=20000,placeholder="設計とその理由を説明してください。")
            submit=st.form_submit_button("AI による採点",type="primary",use_container_width=True)
        if submit:
            if not answer.strip(): st.warning("解答を入力してください。")
            else:
                provider,model=prefs["evaluator_provider"],prefs["evaluator_model"]
                try:
                    with st.spinner(f"{model} で採点中…"):
                        result=evaluate(q,answer,skill,provider,model,key_from(s.nano_key))
                        store.add_attempt(q["id"],answer,result,provider,model)
                    st.success(f'解答を保存しました。得点：{result["score"]}/100.')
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
    if attempts:
        with st.expander("解答履歴の削除"):
            st.warning("この問題の解答履歴をすべて削除します。問題とブックマークは残ります。")
            confirmed=st.checkbox("確認しました",key=f'confirm-{q["id"]}')
            if st.button("履歴を削除",disabled=not confirmed,key=f'delete-{q["id"]}'):
                store.delete_attempts(q["id"]); st.rerun()

def bookmarks_page():
    st.header("ブックマーク")
    questions=store.questions(bookmarked=True)
    st.caption(f"{len(questions)} 件のブックマーク")
    if not questions: st.info("ブックマークした問題をここから復習できます。")
    for q in questions:
        with st.container(border=True):
            a,b=st.columns([5,2])
            with a:
                link("Questions",f'問題 #{q["id"][-8:]}',q["skill"],q["id"])
            a.caption(f'SAP-C03 / スキル {q["skill"]} · {SKILLS[q["skill"]]["title"]} · {difficulty_label(q.get("difficulty"))}')
            if b.button("★ 解除",key=f'remove-{q["id"]}'):
                store.bookmark(q["id"],False); st.rerun()
            st.write(q["body"])
            attempts=store.attempts(q["id"])
            if attempts: st.caption(f'最新得点：{attempts[0]["score"]}/100 · {timestamp(attempts[0]["created"])} JST')
            else: st.caption("解答履歴なし")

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
    "Questions":st.Page(questions_page,title="問題",url_path="questions"),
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
        for name,label in (("Study","学習"),("Questions","問題"),("Bookmarks",f"ブックマーク ({bookmark_count})"),("Settings","設定")):
            link(name,f"**{label}**" if page==pages[name] else label)
page.run()
guide=EXAM_URL
if scope:
    if scope in SKILLS: guide=SKILLS[scope]["url"]
    else:
        domain=next(d for d in DOMAINS if d["id"]==scope.split(".")[0])
        guide=domain["url"] if "." not in scope else next(t for t in domain["tasks"] if t["id"]==scope)["url"]
st.divider()
st.markdown(f"[AWS 公式試験ガイド]({guide})")
st.caption("PrepFox v0.3.0 · 独立した学習ツールです。AI の採点は AWS 公式試験の得点ではありません。")

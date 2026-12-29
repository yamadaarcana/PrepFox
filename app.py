"""PrepFox Streamlit dashboard."""
import random
import streamlit as st
from learning import RUBRIC, RUBRIC_LABELS, generate, evaluate
from difficulty import DIFFICULTIES, difficulty_label
from providers import CODEX_MODELS, NANO_MODELS, PROVIDERS, ProviderError, catalog, key_from
from store import Store, timestamp
from syllabus import DOMAINS, SKILLS, EXAM_URL, EXAM_DESCRIPTION, skill_ids

st.set_page_config(page_title="PrepFox", page_icon="🦊", layout="wide")
# Keep the layout dense without removing study information.
st.markdown("""<style>
.block-container {max-width: 1100px; padding-top: 2rem; padding-bottom: 1.5rem;}
[data-testid="stVerticalBlock"] {gap: .5rem;}
[data-testid="stHorizontalBlock"] {gap: .65rem;}
[data-testid="stMetricValue"] {font-size: 1.45rem;}
[data-testid="stMetricLabel"] {font-size: .82rem;}
[data-testid="stVerticalBlockBorderWrapper"] > div {padding: .6rem .75rem;}
h1 {font-size: 1.65rem !important; padding: .1rem 0 !important;}
h2 {font-size: 1.25rem !important; padding: .1rem 0 !important;}
h3 {font-size: 1.05rem !important; padding: .1rem 0 !important;}
p {margin-bottom: .35rem !important;}
[data-testid="stMarkdownContainer"] p:last-child {margin-bottom: 0 !important;}
@media (max-width: 640px) {
  .block-container {padding: 2rem .8rem 1rem;}
  [data-testid="stHorizontalBlock"] {gap: .4rem;}
}
</style>""", unsafe_allow_html=True)
try:
    store=Store()
except (OSError, ValueError):
    st.error("学習データを開けません。JSON ファイルの権限と形式を確認し、必要に応じてバックアップを復元してください。")
    st.stop()

s=st.session_state
for key,value in {"page":"Study","scope":"","question_id":None,"nano_key":"","catalog_chat":list(CODEX_MODELS),"catalog_nano":list(NANO_MODELS)}.items():
    if key not in s: s[key]=value
if "next_page" in s: s.page=s.pop("next_page")
prefs=store.settings()
bookmark_count=len(store.questions(bookmarked=True))

def go(page, scope=None, question_id=None):
    s.next_page=page
    if scope is not None: s.scope=scope
    if question_id is not None: s.question_id=question_id
    st.rerun()

def heading(title,description,url):
    st.header(title)
    st.caption(description)
    st.markdown(f"[AWS 公式試験ガイド]({url})")

def metrics(prefix):
    m=store.stats(prefix,len(skill_ids(prefix)))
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
        left,score,right=st.columns([7,1.3,1.3],vertical_alignment="center")
        left.markdown(f'**{item["id"]} · {item["title"]}**')
        left.caption(item["description"] + (f'（出題比率 {item["weight"]}%）' if "weight" in item else ""))
        score.caption("習熟度")
        score.markdown(f'**{stat["mastery"]}%**' if stat["mastery"] is not None else "—")
        if right.button("開く →",key=f'open-{item["id"]}',use_container_width=True):
            if target=="skills":
                go("Questions",item["id"],store.questions(item["id"])[0]["id"] if store.questions(item["id"]) else "")
            else: go("Study",item["id"])

def study():
    parts=s.scope.split(".") if s.scope else []
    # Skill pages appear in Questions. Returning to Study from a skill shows its task.
    prefix=".".join(parts[:2])
    if not prefix:
        heading("AWS 認定ソリューションアーキテクト – プロフェッショナル（SAP-C03）",EXAM_DESCRIPTION,EXAM_URL)
        metrics(""); question_actions("")
        st.subheader("出題分野")
        for d in DOMAINS: hierarchy_row(d,"domain")
    elif "." not in prefix:
        domain=next(d for d in DOMAINS if d["id"]==prefix)
        if st.button("← SAP-C03"): go("Study","")
        heading(f'分野 {domain["id"]}: {domain["title"]}',domain["description"],domain["url"])
        metrics(prefix); question_actions(prefix)
        st.subheader("タスク")
        for task in domain["tasks"]: hierarchy_row(task,"task")
    else:
        domain=next(d for d in DOMAINS if d["id"]==prefix.split(".")[0])
        task=next(t for t in domain["tasks"] if t["id"]==prefix)
        if st.button(f'← 分野 {domain["id"]}'): go("Study",domain["id"])
        heading(f'タスク {task["id"]}: {task["title"]}',task["description"],task["url"])
        metrics(prefix); question_actions(prefix)
        st.subheader("スキル")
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
    prefix=s.scope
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
    if s.question_id not in ids: s.question_id=ids[0]
    lookup={q["id"]:q for q in available}
    current=s.question_id
    selected=st.selectbox("問題一覧",ids,index=ids.index(current),
                          format_func=lambda i: f'{lookup[i]["skill"]} · {lookup[i]["body"][:80]}',key=f"select-{prefix}-{current}")
    if selected!=current:
        s.question_id=selected; st.rerun()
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
            a.markdown(f'**問題 #{q["id"][-8:]}**')
            a.caption(f'SAP-C03 / スキル {q["skill"]} · {SKILLS[q["skill"]]["title"]} · {difficulty_label(q.get("difficulty"))}')
            if b.button("★ 解除",key=f'remove-{q["id"]}'):
                store.bookmark(q["id"],False); st.rerun()
            st.write(q["body"])
            attempts=store.attempts(q["id"])
            if attempts: st.caption(f'最新得点：{attempts[0]["score"]}/100 · {timestamp(attempts[0]["created"])} JST')
            else: st.caption("解答履歴なし")
            if st.button("問題を開く →",key=f'unbookmark-open-{q["id"]}',use_container_width=True):
                go("Questions",q["skill"],q["id"])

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

st.title("🦊 PrepFox")
pages=["Study","Questions","Bookmarks","Settings"]
page_labels={"Study":"学習","Questions":"問題","Bookmarks":f"ブックマーク ({bookmark_count})","Settings":"設定"}
st.radio("ナビゲーション",pages,horizontal=True,label_visibility="collapsed",key="page",
         format_func=lambda p: page_labels[p])
if s.page=="Study": study()
elif s.page=="Questions": questions_page()
elif s.page=="Bookmarks": bookmarks_page()
else: settings_page()
st.caption("PrepFox v0.2.0 · 独立した学習ツールです。AI の採点は AWS 公式試験の得点ではありません。")

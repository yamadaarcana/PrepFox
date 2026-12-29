"""PrepFox Streamlit dashboard."""
import random
import streamlit as st
from learning import RUBRIC, generate, evaluate
from providers import CODEX_MODELS, NANO_MODELS, PROVIDERS, ProviderError, catalog, key_from
from store import Store, timestamp
from syllabus import DOMAINS, SKILLS, EXAM_URL, EXAM_DESCRIPTION, skill_ids

st.set_page_config(page_title="PrepFox", page_icon="🦊", layout="centered")
try:
    store=Store()
except (OSError, ValueError):
    st.error("Cannot open the local study JSON file. Check its permissions and format; restore a backup if needed.")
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
    st.write(description)
    st.markdown(f"[Official AWS exam criteria]({url})")

def metrics(prefix):
    m=store.stats(prefix,len(skill_ids(prefix)))
    a,b,c=st.columns(3)
    a.metric("Mastery", f'{m["mastery"]}%' if m["mastery"] is not None else "—")
    b.metric("Questions",m["questions"])
    c.metric("Attempts",m["attempts"])
    st.progress(m["covered"]/m["total"] if m["total"] else 0,text=f'Skill coverage: {m["covered"]}/{m["total"]}')
    st.caption("Mastery = mean latest score per practiced skill, averaging questions within each skill. Unpracticed skills are shown in coverage.")

def create_question(prefix):
    ids=skill_ids(prefix)
    if not ids:
        st.warning("No skills in this scope."); return
    # Prefer skills with the fewest existing questions, choosing randomly among ties.
    existing=store.questions(prefix)
    counts={i:0 for i in ids}
    for q in existing:
        if q["skill"] in counts: counts[q["skill"]]+=1
    skill=SKILLS[random.choice([i for i,n in counts.items() if n==min(counts.values())])]
    provider,model=prefs["writer_provider"],prefs["writer_model"]
    try:
        with st.spinner(f"Generating a question with {model}…"):
            question,reference=generate(skill,provider,model,key_from(s.nano_key),
                                       [q["body"] for q in store.questions(skill["id"])])
            ident=store.add_question(skill["id"],question,reference,provider,model)
    except (ProviderError,OSError,ValueError) as exc:
        st.error(str(exc)); return
    go("Questions",prefix,ident)

def question_actions(prefix):
    a,b=st.columns(2)
    if a.button("Generate random question",key=f"gen-{prefix}",type="primary",use_container_width=True):
        create_question(prefix)
    saved=store.questions(prefix)
    if b.button("Practice saved question",key=f"practice-{prefix}",disabled=not saved,use_container_width=True):
        go("Questions",prefix,random.choice(saved)["id"])

def hierarchy_row(item, target):
    stat=store.stats(item["id"],len(skill_ids(item["id"])))
    with st.container(border=True):
        left,right=st.columns([4,1])
        left.markdown(f'**{item["id"]} · {item["title"]}**')
        left.write(item["description"])
        if "weight" in item: left.caption(f'{item["weight"]}% of scored exam content')
        right.metric("Mastery",f'{stat["mastery"]}%' if stat["mastery"] is not None else "—")
        if right.button("Open →",key=f'open-{item["id"]}',use_container_width=True):
            if target=="skills":
                go("Questions",item["id"],store.questions(item["id"])[0]["id"] if store.questions(item["id"]) else "")
            else: go("Study",item["id"])

def study():
    parts=s.scope.split(".") if s.scope else []
    # Skill pages appear in Questions. Returning to Study from a skill shows its task.
    prefix=".".join(parts[:2])
    if not prefix:
        heading("AWS Certified Solutions Architect – Professional (SAP-C03)",EXAM_DESCRIPTION,EXAM_URL)
        metrics(""); question_actions("")
        st.subheader("Content domains")
        for d in DOMAINS: hierarchy_row(d,"domain")
    elif "." not in prefix:
        domain=next(d for d in DOMAINS if d["id"]==prefix)
        if st.button("← SAP-C03"): go("Study","")
        heading(f'Domain {domain["id"]}: {domain["title"]}',domain["description"],domain["url"])
        metrics(prefix); question_actions(prefix)
        st.subheader("Tasks")
        for task in domain["tasks"]: hierarchy_row(task,"task")
    else:
        domain=next(d for d in DOMAINS if d["id"]==prefix.split(".")[0])
        task=next(t for t in domain["tasks"] if t["id"]==prefix)
        if st.button(f'← Domain {domain["id"]}'): go("Study",domain["id"])
        heading(f'Task {task["id"]}: {task["title"]}',task["description"],task["url"])
        metrics(prefix); question_actions(prefix)
        st.subheader("Skills")
        for skill in task["skills"]: hierarchy_row(skill,"skills")

def render_attempt(attempt, number):
    with st.container(border=True):
        left,right=st.columns([3,1])
        left.markdown(f"**Attempt #{number}**")
        left.caption(timestamp(attempt["created"])+" JST")
        right.metric("Score",f'{attempt["score"]}/100')
        st.write(attempt["answer"])
        e=attempt["evaluation"]
        st.markdown("**AI feedback**"); st.write(e["feedback"])
        with st.expander("Rubric and example answer"):
            for label,max_points in RUBRIC.items():
                points=e["scores"][label]
                st.progress(points/max_points,text=f"{label.replace('_',' ').title()}: {points}/{max_points}")
            st.write(e["example_answer"])
            st.caption(f'Evaluated by {attempt["provider"]} / {attempt["model"]}')

def questions_page():
    prefix=s.scope
    st.caption("SAP-C03" + (f" / {prefix}" if prefix else " / All skills"))
    if prefix in SKILLS:
        st.subheader(f'Skill {prefix}: {SKILLS[prefix]["title"]}')
        st.write(SKILLS[prefix]["description"])
    question_actions(prefix)
    available=store.questions(prefix)
    if not available:
        st.info("No saved questions in this scope. Generate a new question using your selected AI model.")
        return
    ids=[q["id"] for q in available]
    if s.question_id not in ids: s.question_id=ids[0]
    lookup={q["id"]:q for q in available}
    current=s.question_id
    selected=st.selectbox("Question bank",ids,index=ids.index(current),
                          format_func=lambda i: f'{lookup[i]["skill"]} · {lookup[i]["body"][:80]}',key=f"select-{prefix}-{current}")
    if selected!=current:
        s.question_id=selected; st.rerun()
    q=store.get_question(selected)
    if q is None: st.warning("Question not found."); return
    skill=SKILLS[q["skill"]]
    with st.container(border=True):
        a,b=st.columns([5,2])
        a.subheader(f'Question #{q["id"][-8:]}')
        a.caption(f'Skill {skill["id"]} · {skill["title"]}')
        if b.button("★ Bookmarked" if q["bookmarked"] else "☆ Bookmark",key=f'bookmark-{q["id"]}',use_container_width=True):
            store.bookmark(q["id"],not q["bookmarked"]); st.rerun()
        st.write(q["body"])
        st.caption(f'Question source: {q["provider"]} / {q["model"]}')
        with st.form(f'answer-{q["id"]}',clear_on_submit=False):
            answer=st.text_area("Your answer",height=200,max_chars=20000,placeholder="Explain your architecture and reasons.")
            submit=st.form_submit_button("Submit for AI evaluation",type="primary",use_container_width=True)
        if submit:
            if not answer.strip(): st.warning("Enter an answer before submitting.")
            else:
                provider,model=prefs["evaluator_provider"],prefs["evaluator_model"]
                try:
                    with st.spinner(f"Evaluating your answer with {model}…"):
                        result=evaluate(q,answer,skill,provider,model,key_from(s.nano_key))
                        store.add_attempt(q["id"],answer,result,provider,model)
                    st.success(f'Answer saved. Score: {result["score"]}/100.')
                except (ProviderError,OSError,ValueError) as exc: st.error(str(exc))
    st.subheader("Answer history")
    attempts=store.attempts(q["id"])
    if not attempts: st.caption("No attempts yet. Submit your first written answer.")
    for i,a in enumerate(attempts): render_attempt(a,len(attempts)-i)
    if attempts:
        with st.expander("Delete attempt history"):
            st.warning("This permanently deletes all attempts for this question, not the question or bookmark.")
            confirmed=st.checkbox("I understand",key=f'confirm-{q["id"]}')
            if st.button("Delete history",disabled=not confirmed,key=f'delete-{q["id"]}'):
                store.delete_attempts(q["id"]); st.rerun()

def bookmarks_page():
    st.header("Bookmarks")
    questions=store.questions(bookmarked=True)
    st.caption(f"{len(questions)} bookmarked questions")
    if not questions: st.info("Bookmark questions to revisit them here.")
    for q in questions:
        with st.container(border=True):
            a,b=st.columns([5,2])
            a.markdown(f'**Question #{q["id"][-8:]}**')
            a.caption(f'SAP-C03 / Skill {q["skill"]} · {SKILLS[q["skill"]]["title"]}')
            if b.button("★ Remove",key=f'remove-{q["id"]}'):
                store.bookmark(q["id"],False); st.rerun()
            st.write(q["body"])
            attempts=store.attempts(q["id"])
            if attempts: st.caption(f'Latest score: {attempts[0]["score"]}/100 · {timestamp(attempts[0]["created"])} JST')
            else: st.caption("No attempts yet")
            if st.button("Open question →",key=f'unbookmark-open-{q["id"]}',use_container_width=True):
                go("Questions",q["skill"],q["id"])

def settings_page():
    st.header("Settings")
    st.caption("Choose independent AI models for question generation and answer evaluation.")
    st.subheader("Provider connections")
    st.caption("ChatGPT uses the Codex CLI account on this server. Install the CLI and run codex login if needed.")
    st.text_input("NanoGPT API key (session only)",type="password",key="nano_input",
                  value=s.nano_key,on_change=lambda: setattr(s,"nano_key",s.nano_input))
    if key_from(s.nano_key): st.caption("NanoGPT key available. The key is not saved to study.json.")
    else: st.caption("Alternatively set NANOGPT_API_KEY in the server environment.")
    for provider,cat_key in [("ChatGPT","catalog_chat"),("NanoGPT","catalog_nano")]:
        if st.button(f"Refresh {provider} model list",key=f"refresh-{provider}"):
            try:
                with st.spinner("Fetching model catalog…"): s[cat_key]=catalog(provider,key_from(s.nano_key))
                st.success(f'{len(s[cat_key])} model IDs returned. Model access is not guaranteed.')
            except ProviderError as exc: st.error(str(exc))
    values={}
    for role,title in [("writer","Question generator"),("evaluator","Answer evaluator")]:
        st.subheader(title)
        provider=st.selectbox("Provider",PROVIDERS,index=PROVIDERS.index(prefs[f"{role}_provider"]),key=f"{role}-provider")
        models=list(s.catalog_chat if provider=="ChatGPT" else s.catalog_nano)
        default=prefs[f"{role}_model"] if provider==prefs[f"{role}_provider"] else models[0]
        if default not in models: models.insert(0,default)
        model=st.selectbox("Model",models,index=models.index(default),key=f"{role}-{provider}-model")
        values[f"{role}_provider"]=provider; values[f"{role}_model"]=model
    if st.button("Save settings",type="primary"):
        store.save_settings(values); st.success("Preferences saved.")
    st.divider()
    st.subheader("Study data")
    st.write("Questions, bookmarks, attempts and model preferences are stored as plain JSON text on this server. No database is used.")
    st.caption("Default path: .prepfox/study.json. The public code repository never receives study data or API keys.")
    st.download_button("Export private study JSON",data=store.export(),file_name="prepfox-study.json",mime="application/json")
    st.caption("GitHub study-data sync is not enabled until a separate private destination is configured.")

st.title("🦊 PrepFox")
st.caption("AI certification trainer")
pages=["Study","Questions","Bookmarks","Settings"]
st.radio("Navigation",pages,horizontal=True,label_visibility="collapsed",key="page",
         format_func=lambda p: f"Bookmarks ({bookmark_count})" if p=="Bookmarks" else p)
if s.page=="Study": study()
elif s.page=="Questions": questions_page()
elif s.page=="Bookmarks": bookmarks_page()
else: settings_page()
st.divider()
st.caption("PrepFox v0.1.0 · Independent practice tool. AI judgments are not official AWS exam scores.")

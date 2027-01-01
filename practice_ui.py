"""Multiple-choice practice and self-reviewed interviews."""
from importlib.util import find_spec
from pathlib import Path
from subprocess import SubprocessError

import streamlit as st

import grade1 as g
from jobs import submit_study_help
from providers import key_from
import listening_audio
from store import timestamp
from writing_ui import prose


controls = st.components.v2.component(
    "grade1_practice_controls",
    html="""<div class="controls"><button type="button" id="start"></button>
            <button type="button" id="reset"></button><span id="status" role="status"></span></div>""",
    css="""
        .controls {display:flex; align-items:center; flex-wrap:wrap; gap:.65rem;
                   font: .85rem system-ui,sans-serif; color:var(--st-text-color);}
        button {padding:.55rem .85rem; font:inherit; font-weight:600; cursor:pointer;
                color:inherit; background:transparent; border:1px solid #536070; border-radius:7px;}
        #start {background:var(--st-primary-color); color:#19130e; border-color:var(--st-primary-color);}
        button:disabled {opacity:.55; cursor:default;}
        #status {font-variant-numeric:tabular-nums;}
    """,
    js=Path(__file__).with_name("practice_controls.js").read_text(encoding="utf-8"),
)


@st.cache_data(max_entries=8, ttl=900, show_spinner=False)
def server_audio(transcript, questions):
    return listening_audio.render(transcript, questions)


def listening_settings():
    if find_spec("espeakng_loader") is not None:
        st.toggle("Use server audio", key="server-reader", persist_state="session")


def playback(ident, transcript, questions):
    available = find_spec("espeakng_loader") is not None
    if available and st.session_state.get("server-reader"):
        try:
            st.audio(server_audio(transcript, questions), format="audio/wav")
            return
        except (OSError, ValueError, SubprocessError):
            st.warning("Server audio is unavailable. Try the browser player or transcript.")
    controls(data={"script": transcript, "questions": questions}, key=f"listen-{ident}")
    st.caption("Playback uses your browser’s English voices. " +
               ("Switch to server audio if a voice is unavailable." if available
                else "Open the transcript if a voice is unavailable."))


def choice_review(attempt, items):
    for i, (item, selected) in enumerate(zip(items, attempt["evaluation"]["choices"]), 1):
        correct = item["correct"]
        st.markdown(f'**Question {i} · {"Correct" if selected == correct else "Incorrect"}**')
        if selected != correct:
            prose(f'Your choice · {selected}. {item["options"][selected - 1]}')
        prose(f'Answer · {correct}. {item["options"][correct - 1]}')
        prose(item["explanation"])


def choice_practice(store, q, task):
    ident, skill, ref = q["id"], q["skill"], q["expected"]
    items = ref["items"]
    listening = task["area"] == "listening"
    spoken = listening and skill != g.REAL_LIFE
    if not listening and len(items) > 1:
        article, answer_panel = st.columns([1.1, 1], gap="large")
        with article:
            prose(q["body"])
        with answer_panel:
            answer_choices(store, q, items, listening)
        return
    prose(q["body"])
    if skill == g.SENTENCE:
        sentence_practice(store, q)
        return
    if listening:
        if not spoken:
            prose(items[0]["stem"])
        playback(ident, ref["transcript"], [item["stem"] for item in items] if spoken else [])
        with st.expander("Transcript and questions"):
            prose(ref["transcript"])
            for item in items:
                prose(item["stem"])
    answer_choices(store, q, items, listening)


def queue_study_help(store, q, attempt_id, choice, prompt):
    state = st.session_state
    pending = state.eiken_work["study_jobs"]
    if attempt_id not in pending:
        state.pop(f"study-error-{attempt_id}", None)
        pending[attempt_id] = submit_study_help(
            store, q, attempt_id, choice, prompt, store.settings(), key_from(state.nano_key))


def save_choices(store, q, selected, prompt=""):
    items = q["expected"]["items"]
    if None in selected:
        st.warning("Choose one option for each question.")
        return
    score = sum(choice == item["correct"] for choice, item in zip(selected, items))
    evaluation = dict(score=score, max_score=len(items), choices=selected)
    if prompt:
        evaluation["study_prompt"] = prompt
    try:
        attempt_id = store.add_attempt(q["id"], ", ".join(map(str, selected)),
                                       evaluation, "Local", "Answer key")
    except (ValueError, OSError):
        st.error("Could not save your answers. Check the storage directory.")
        return
    if prompt:
        queue_study_help(store, q, attempt_id, selected[0], prompt)
    if q["skill"] != g.SENTENCE:
        st.session_state["last_checked"] = q["id"]
    st.rerun()


def sentence_form(store, q):
    ident = q["id"]
    number = len(q["attempts"])
    options = q["expected"]["items"][0]["options"]
    with st.form(f"choices-{ident}-{number}", border=False):
        left, right = st.columns([1, 1.3], gap="medium")
        with left:
            selection = st.radio("Try again" if number else "Your answer", [1, 2, 3, 4], index=None,
                                 format_func=lambda n: f"{n}. {options[n - 1]}",
                                 key=f"choice-{ident}-{number}-1")
        with right:
            prompt = st.text_area("Ask AI about this sentence (optional)", height=100, max_chars=2000,
                                  placeholder="For example, why does this word fit better than the others?",
                                  key=f"study-prompt-{ident}-{number}")
            st.caption("Only your choice affects the score. Leave this blank to skip AI help.")
        submit = st.form_submit_button("Check again" if number else "Check answer", type="primary",
                                       key=f"check-{ident}-{number}", icon=":material/check_circle:")
    if submit:
        save_choices(store, q, [selection], prompt.strip())


def sentence_review(store, q, attempt):
    evaluation = attempt["evaluation"]
    item = q["expected"]["items"][0]
    selected = evaluation["choices"][0]
    answer = item["correct"]
    if selected != answer:
        prose(f'Your choice · {selected}. {item["options"][selected - 1]}')
    prose(f'Correct answer · {answer}. {item["options"][answer - 1]}')
    prose(item["explanation"])
    prompt = evaluation.get("study_prompt")
    if not prompt:
        return
    ident = attempt["id"]
    st.markdown("**Your study question**")
    prose(prompt)
    if evaluation.get("study_response"):
        st.markdown("**AI explanation**")
        prose(evaluation["study_response"])
        st.caption(f'{evaluation["study_provider"]} · {evaluation["study_model"]}')
    elif ident in st.session_state.eiken_work["study_jobs"]:
        st.caption("Preparing your explanation…")
    else:
        error = st.session_state.get(f"study-error-{ident}", "The explanation is unavailable.")
        st.warning(f"{error} Your score is saved.")
        if st.button("Retry explanation", key=f"retry-study-{ident}", icon=":material/refresh:"):
            queue_study_help(store, q, ident, selected, prompt)
            st.rerun()


def sentence_practice(store, q):
    attempts = q["attempts"]
    if not attempts:
        sentence_form(store, q)
        return
    for i, attempt in enumerate(attempts):
        status = "Correct" if attempt["score"] else "Incorrect"
        title = f'Attempt {len(attempts) - i} · {status} · {timestamp(attempt["created"])} JST'
        if i == 0:
            with st.container(border=True, key=f'attempt-pane-{attempt["id"]}'):
                st.markdown(f"**{title}**")
                sentence_review(store, q, attempt)
                st.divider()
                sentence_form(store, q)
        else:
            with st.expander(title, key=f'past-attempt-{attempt["id"]}'):
                sentence_review(store, q, attempt)


def answer_choices(store, q, items, listening):
    ident, skill = q["id"], q["skill"]
    attempts = q["attempts"]
    selected = []
    with st.form(f"choices-{ident}-{len(attempts)}", border=False):
        for number, item in enumerate(items, 1):
            if not listening and skill != g.GAPS:
                prose(item["stem"])
            label = "Gap" if skill == g.GAPS else "Question"
            selected.append(st.radio(f"{label} {number}", [1, 2, 3, 4], index=None,
                                     format_func=lambda n, row=item: f'{n}. {row["options"][n - 1]}',
                                     key=f"choice-{ident}-{len(attempts)}-{number}"))
        submit = st.form_submit_button("Check answers", type="primary", icon=":material/check_circle:")
    if submit:
        save_choices(store, q, selected)
    if attempts:
        st.subheader("Answer history", anchor=False)
        latest = st.session_state.get("last_checked") == ident
        if latest:
            del st.session_state["last_checked"]
        for index, attempt in enumerate(attempts):
            label = (f'Attempt {len(attempts) - index} · {attempt["score"]}/{len(items)} correct'
                     f' · {timestamp(attempt["created"])} JST')
            with st.expander(label, expanded=latest and index == 0):
                choice_review(attempt, items)


def timer(key, phases):
    controls(data={"phases": phases}, key=f"timer-{key}")


def examiner_questions(questions, key):
    timer(key, [["Discussion", 240]])
    for i, question in enumerate(questions, 1):
        with st.expander(f"Examiner question {i}", expanded=i == 1):
            prose(question)


def speaking_practice(store, q):
    ident, skill, ref = q["id"], q["skill"], q["expected"]
    topic = q["body"]
    key = ident
    if skill == g.SPEECH:
        st.markdown("**Topic card**")
        topics = ref["topics"]
        choice = st.radio("Choose one topic", range(5), index=None,
                          format_func=lambda i: topics[i]["topic"], key=f"topic-{ident}",
                          persist_state="session")
        if choice is None:
            return
        topic = topics[choice]["topic"]
        key = f"{ident}-{choice}"
        timer(key, [["Preparation", 60], ["Speech", 120]])
        with st.expander("Continue to Q&A on your topic"):
            examiner_questions(topics[choice]["questions"], f"{ident}-{choice}-followup")
    elif skill == g.CONVERSATION:
        prose(topic)
        timer(ident, [["Conversation", 60]])
        with st.expander("Follow-up question"):
            prose(ref["followup"])
    else:
        st.markdown("**Speech topic**")
        prose(topic)
        examiner_questions(ref["questions"], ident)
    st.caption("You can record and replay your response in this session. Only the topic and notes are saved.")
    recording = st.audio_input("Record your response (optional)", key=f"record-{key}")
    if recording is not None:
        st.audio(recording)
    with st.form(f"speaking-{key}", border=False, clear_on_submit=True):
        note = st.text_area("Self-review notes (optional)", max_chars=4000,
                            placeholder="What did you explain clearly? What would you change next time?")
        if st.form_submit_button("Log speaking practice", type="primary"):
            try:
                store.add_attempt(ident, note.strip(), dict(score=None, topic=topic), "Self", "Speaking")
            except (OSError, ValueError):
                st.error("Could not save your practice. Check the storage directory.")
            else:
                q["attempts"] = store.attempts(ident)
                st.success("Practice logged.")
    for i, attempt in enumerate(q["attempts"]):
        with st.expander(f'Practice · {timestamp(attempt["created"])} JST', expanded=i == 0,
                         key=f'practice-attempt-{attempt["id"]}'):
            prose(attempt["evaluation"]["topic"])
            if attempt["answer"]:
                prose(attempt["answer"])

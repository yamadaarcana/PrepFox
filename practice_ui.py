"""Multiple-choice practice and self-reviewed interviews."""
from html import escape
from importlib.util import find_spec
from pathlib import Path
from subprocess import SubprocessError

import streamlit as st

import grade1 as g
from grade1_samples import SAMPLES
from jobs import submit_study_help
from providers import key_from
import listening_audio
from store import study_entry, timestamp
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


def choice_practice(store, q, task):
    ident, skill, ref = q["id"], q["skill"], q["expected"]
    items = ref["items"]
    prose(q["body"])
    if task["area"] == "reading":
        reading_practice(store, q)
        return

    spoken = skill != g.REAL_LIFE
    if not spoken:
        prose(items[0]["stem"])
    playback(ident, ref["transcript"], [item["stem"] for item in items] if spoken else [])
    with st.expander("Transcript and questions"):
        prose(ref["transcript"])
        for item in items:
            prose(item["stem"])
    listening_choices(store, q, items)


def study_job_id(attempt_id, item_number):
    # Only older attempts can have separate help requests for individual items.
    return attempt_id if item_number is None else f"{attempt_id}-{item_number}"


def queue_study_help(store, q, attempt_id, evaluation, item_number=None):
    state = st.session_state
    pending = state.eiken_work["study_jobs"]
    ident = study_job_id(attempt_id, item_number)
    if ident not in pending:
        state.pop(f"study-error-{ident}", None)
        prompt = study_entry(evaluation, item_number)["study_prompt"]
        pending[ident] = submit_study_help(
            store, q, attempt_id, evaluation["choices"], prompt, store.settings(), key_from(state.nano_key),
            item_number=item_number)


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
        queue_study_help(store, q, attempt_id, evaluation)
    if g.TASKS[q["skill"]]["area"] == "listening":
        st.session_state["last_checked"] = q["id"]
    st.rerun()


def options_for(q, number, label):
    options = q["expected"]["items"][number - 1]["options"]
    return st.radio(label, [1, 2, 3, 4], index=None, format_func=lambda n: f"{n}. {options[n - 1]}",
                    key=f'choice-{q["id"]}-{len(q["attempts"])}-{number}')


def study_box(subject, placeholder, key):
    return st.text_area(f"Ask AI about {subject} (optional)", height=100, max_chars=2000,
                        placeholder=placeholder, key=key)


def reading_form(store, q):
    ident, skill = q["id"], q["skill"]
    count = len(q["attempts"])
    prompt_key = f"study-prompt-{ident}-{count}"
    selected = []
    with st.form(f"choices-{ident}-{count}", border=False):
        if skill == g.SENTENCE:
            left, right = st.columns([1, 1.3], gap="medium")
            with left:
                selected.append(options_for(q, 1, "Try again" if count else "Your answer"))
            with right:
                prompt = study_box("this sentence", "Why does this word fit better than the others?", prompt_key)
                st.caption("Only your choice affects the score. Leave this blank to skip AI help.")
            label = "Check answer"
        else:
            if count:
                st.markdown("**Try again**")
            for number, item in enumerate(q["expected"]["items"], 1):
                if number > 1:
                    st.divider()
                title = "Gap" if skill == g.GAPS else "Question"
                if skill != g.GAPS:
                    prose(item["stem"])
                selected.append(options_for(q, number, f"{title} {number}"))
            example = ("Which clues explain the answers to gaps 1 and 3?" if skill == g.GAPS
                       else "What evidence supports the answer to question 2?")
            prompt = study_box("this passage", example, prompt_key)
            st.caption("Only your choices affect the score. Leave this blank to skip AI help.")
            label = "Check answers"
        submit = st.form_submit_button("Check again" if count else label, type="primary",
                                       key=f"check-{ident}-{count}", icon=":material/check_circle:")
    if submit:
        save_choices(store, q, selected, prompt.strip())


def show_study_help(store, q, attempt, item_number=None):
    entry = study_entry(attempt["evaluation"], item_number)
    prompt = entry.get("study_prompt")
    if not prompt:
        return
    ident = study_job_id(attempt["id"], item_number)
    st.markdown("**Your study question**")
    prose(prompt)
    if entry.get("study_response"):
        st.markdown("**AI explanation**")
        prose(entry["study_response"])
        st.caption(f'{entry["study_provider"]} · {entry["study_model"]}')
    elif ident in st.session_state.eiken_work["study_jobs"]:
        st.caption("Preparing your explanation…")
    else:
        error = st.session_state.get(f"study-error-{ident}", "The explanation is unavailable.")
        st.warning(f"{error} Your score is saved.")
        if st.button("Retry explanation", key=f"retry-study-{ident}", icon=":material/refresh:"):
            queue_study_help(store, q, attempt["id"], attempt["evaluation"], item_number)
            st.rerun()


def sentence_pronunciation(q, attempt_id, word):
    ipa = q["expected"].get("pronunciation")
    if not ipa and q["expected"]["items"] == SAMPLES[g.SENTENCE]["items"]:
        ipa = SAMPLES[g.SENTENCE]["pronunciation"]
    if not ipa and find_spec("espeakng_loader") is not None:
        try:
            estimate = listening_audio.transcribe(word)
            if estimate:
                ipa = f"/{estimate}/"
        except (OSError, ValueError, SubprocessError):
            pass  # A missing voice must never prevent answer review.
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        st.html(f'<div class="sentence-pronunciation"><strong>{escape(word)}</strong> '
                f'<span>{escape(ipa or "")}</span></div>', width="content")
        controls(data={"script": word, "questions": [], "pronunciation": True},
                 key=f"pronounce-{attempt_id}")


def choice_review(store, q, attempt):
    skill = q["skill"]
    items = q["expected"]["items"]
    for number, (item, selected) in enumerate(zip(items, attempt["evaluation"]["choices"]), 1):
        answer = item["correct"]
        if skill == g.SENTENCE:
            sentence_pronunciation(q, attempt["id"], item["options"][answer - 1])
        else:
            label = "Gap" if skill == g.GAPS else "Question"
            status = "Correct" if selected == answer else "Incorrect"
            st.markdown(f"**{label} {number} · {status}**")
            if skill in (g.PASSAGE, g.EXTENDED):
                prose(item["stem"])
        if selected != answer:
            prose(f'Your choice · {selected}. {item["options"][selected - 1]}')
        prose(f'Correct answer · {answer}. {item["options"][answer - 1]}')
        prose(item["explanation"])
        if "study_items" in attempt["evaluation"]:
            show_study_help(store, q, attempt, number)
    if "study_prompt" in attempt["evaluation"]:
        show_study_help(store, q, attempt)


def reading_practice(store, q):
    attempts = q["attempts"]
    if not attempts:
        reading_form(store, q)
        return
    sentence = q["skill"] == g.SENTENCE
    for i, attempt in enumerate(attempts):
        if sentence:
            status = "Correct" if attempt["score"] else "Incorrect"
        else:
            status = f'{attempt["score"]}/{len(q["expected"]["items"])} correct'
        title = f'Attempt {len(attempts) - i} · {status} · {timestamp(attempt["created"])} JST'
        if i == 0:
            with st.container(border=True, key=f'attempt-pane-{attempt["id"]}'):
                if sentence:
                    st.markdown(f"**{title}**")
                    choice_review(store, q, attempt)
                    st.divider()
                else:
                    with st.expander(title, expanded=True, key=f'result-{attempt["id"]}'):
                        choice_review(store, q, attempt)
                reading_form(store, q)
        else:
            with st.expander(title, key=f'past-attempt-{attempt["id"]}'):
                choice_review(store, q, attempt)


def listening_choices(store, q, items):
    ident = q["id"]
    attempts = q["attempts"]
    with st.form(f"choices-{ident}-{len(attempts)}", border=False):
        selected = [options_for(q, i, f"Question {i}") for i in range(1, len(items) + 1)]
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
                choice_review(store, q, attempt)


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

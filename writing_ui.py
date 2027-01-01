"""English writing practice views. Shared navigation and jobs live in app.py."""
from html import escape

import streamlit as st

import eiken
from jobs import submit_grade
from providers import key_from
from store import timestamp


def overview(store, link):
    st.header("Grade 1 writing", anchor=False)
    for column, task in zip(st.columns(2), eiken.TASKS.values()):
        scope = task["id"]
        stats = store.stats(scope)
        with column, st.container(border=True, key=f"writing-card-{task['part']}"):
            st.markdown(f'<div class="writing-part">PART {task["part"]} &nbsp; / &nbsp; {eiken.target(task)}</div>',
                        unsafe_allow_html=True)
            st.subheader(task["title"], anchor=False)
            st.write(task["instruction"])
            average = stats["average_score"]
            score = "—" if average is None else f"{average:g}/{eiken.MAX_SCORE}"
            st.caption(f'Prompts {stats["questions"]} · Attempts {stats["attempts"]} · Average {score}')
            link("Study", f'Practice {task["title"].lower()}', scope,
                 icon=":material/arrow_forward:", icon_position="right", width="stretch")
    st.caption("Start with a sample or generate a new prompt. AI reviews use the model selected in Settings.")


def word_counter(answer, task):
    # Only static code and integer counts enter the markup. The typed text stays in
    # Streamlit's native editor. Count locally between server reruns, including paste.
    low, high = task["words"]
    count = eiken.word_count(answer)
    st.markdown(f'<div id="writing-count" data-low="{low}" data-high="{high}" '
                f'data-valid="{str(low <= count <= high).lower()}">{count} words · Target {low}–{high}</div>',
                unsafe_allow_html=True)
    st.html(f"""<script>
    (() => {{
      function refresh() {{
        const box = document.querySelector(".st-key-writing_editor textarea");
        const label = document.getElementById("writing-count");
        if (!box || !label) return;
        const n = (box.value.match(/{eiken.WORD_PATTERN}/g) || []).length;
        const {{low, high}} = label.dataset;
        label.textContent = n + (n === 1 ? " word" : " words") + " · Target " + low + "–" + high;
        label.dataset.valid = n >= +low && n <= +high;
      }}
      if (window.prepfoxCount) document.removeEventListener("input", window.prepfoxCount);
      window.prepfoxCount = refresh;
      document.addEventListener("input", refresh);
      refresh();
    }})();
    </script>""", unsafe_allow_javascript=True)


def render_attempt(attempt, number):
    evaluation = attempt["evaluation"]
    with st.container(border=True, key=f'attempt-pane-{attempt["id"]}'):
        st.subheader(f'Attempt {number} · {attempt["score"]}/{eiken.MAX_SCORE}', anchor=False)
        st.caption(f'{timestamp(attempt["created"])} JST · {eiken.word_count(attempt["answer"])} words'
                   f' · {attempt["provider"]} / {attempt["model"]}')
        st.markdown("**Your answer**")
        prose(attempt["answer"])
        for column, (key, limit) in zip(st.columns(4), eiken.RUBRIC.items()):
            value = evaluation["scores"][key]
            column.progress(value / limit, text=f"{key.title()} {value}/{limit}")
        st.markdown("**Feedback**")
        prose(evaluation["feedback"])
        st.markdown("**Model answer**")
        prose(evaluation["example_answer"])


def prose(text):
    st.html(f'<div class="writing-prose">{escape(text)}</div>')


def editor(store, q, task, grades, link):
    state = st.session_state
    ident = q["id"]
    key = f"answer-text-{ident}"
    busy = ident in grades
    failure = state.pop(f"failed-{ident}", None)
    score = state.pop(f"graded-{ident}", None)
    if busy:
        state[key] = grades[ident][1]
    elif failure:
        state[key] = failure[0]
    elif score is not None:
        state[key] = ""
    with st.container(key="writing_editor"):
        answer = st.text_area("Your response", key=key, height=330 if task["id"] == eiken.SUMMARY else 290,
                              placeholder=f'Write your {task["title"].lower()} here…',
                              max_chars=20000, disabled=busy, persist_state="session")
        word_counter(answer, task)
        if st.button("Review my writing", type="primary", icon=":material/check_circle:",
                     key=f"review-{ident}", disabled=busy):
            if not eiken.word_count(answer):
                st.warning("Enter an English response before requesting a review.")
            else:
                prefs = store.settings()
                future = submit_grade(store, q, answer, prefs["evaluator_provider"],
                                      prefs["evaluator_model"], key_from(state.nano_key))
                grades[ident] = (future, answer)
                st.rerun()
        if failure:
            st.error(failure[1] + " Your response is still here.")
            link("Logs", "View logs", icon=":material/receipt_long:")
        if score is not None:
            st.success(f"Review saved · {score}/{eiken.MAX_SCORE}")
        st.caption("Drafts stay in this session. Reviews send your answer to the selected AI provider.")


def practice(store, scope, question_id, grades, link, question_actions, bookmark, delete):
    if not scope:
        overview(store, link)
        return
    task = eiken.TASKS[scope]
    with st.container(horizontal=True, key="breadcrumbs", vertical_alignment="center"):
        link("Study", "Grade 1 writing")
        st.markdown(f'/ &nbsp; Part {task["part"]} · {task["title"]}', width="content")
    with st.container(horizontal=True, vertical_alignment="bottom"):
        with st.container():
            st.header(f'{task["title"]} · {eiken.target(task)}', anchor=False)
            st.write(task["instruction"])
        with st.container(width="content"):
            question_actions(scope)
    questions = sorted(store.questions(scope), key=lambda item: item["number"], reverse=True)
    if not questions:
        st.info("Generate a prompt to start practicing.")
        return
    index = next((i for i, q in enumerate(questions) if q["id"] == question_id), 0)
    q = questions[index]
    # A background batch can finish while the writer is typing. Keep a stable
    # question ID across reruns so a newer prompt never takes over the draft.
    if question_id != q["id"]:
        st.query_params["q"] = q["id"]
    with st.container(border=True, key=f'question-pane-{q["id"]}'):
        with st.container(horizontal=True, vertical_alignment="center"):
            with st.container():
                st.subheader(f'{task["title"]} #{q["number"]}', anchor=False)
                source = "Original sample" if q["provider"] == "Sample" else q["model"]
                st.caption(f'{timestamp(q["created"])} JST · {source}')
            for offset, direction in ((1, "Older"), (-1, "Newer")):
                if 0 <= index + offset < len(questions):
                    link("Study", direction, scope, questions[index + offset]["id"], width="content")
            bookmark(q)
        if scope == eiken.SUMMARY:
            article, response = st.columns(2, gap="large")
            with article:
                st.markdown(f'**Article** · {eiken.word_count(q["body"])} words')
                prose(q["body"])
            with response:
                editor(store, q, task, grades, link)
        else:
            prose(q["body"])
            editor(store, q, task, grades, link)
        with st.expander(f'Sample answer · {eiken.word_count(q["expected"])} words'):
            prose(q["expected"])
        attempts = store.attempts(q["id"])
        if attempts:
            st.subheader("Review history", anchor=False)
            for i, attempt in enumerate(attempts):
                number = len(attempts) - i
                if i == 0:
                    render_attempt(attempt, number)
                else:
                    with st.expander(f'Attempt {number} · {timestamp(attempt["created"])} · '
                                     f'{attempt["score"]}/{eiken.MAX_SCORE}'):
                        render_attempt(attempt, number)
        delete(q, q["id"] in grades)

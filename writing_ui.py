"""English writing practice views. Shared navigation and jobs live in app.py."""
from html import escape

import streamlit as st

import eiken
from jobs import submit_grade
from providers import key_from
from store import timestamp


def word_counter(answer, task):
    # Only static code and integer counts enter the markup. The typed text stays in
    # Streamlit's native editor. Count locally between server reruns, including paste.
    low, high = task["words"]
    count = eiken.word_count(answer)
    st.markdown(f'<div class="writing-count" data-low="{low}" data-high="{high}" '
                f'data-valid="{str(low <= count <= high).lower()}">{count} words · Target {low}–{high}</div>',
                unsafe_allow_html=True)


def live_word_counts():
    st.html(f"""<script>
    (() => {{
      function refresh(box) {{
        const editor = box.closest('[class*="st-key-writing_editor-"]');
        const label = editor?.querySelector(".writing-count");
        if (!label) return;
        const n = (box.value.match(/{eiken.WORD_PATTERN}/g) || []).length;
        const {{low, high}} = label.dataset;
        label.textContent = n + (n === 1 ? " word" : " words") + " · Target " + low + "–" + high;
        label.dataset.valid = n >= +low && n <= +high;
      }}
      if (window.prepfoxCount) document.removeEventListener("input", window.prepfoxCount);
      window.prepfoxCount = event => refresh(event.target);
      document.addEventListener("input", window.prepfoxCount);
      document.querySelectorAll('[class*="st-key-writing_editor-"] textarea').forEach(refresh);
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
    failure_key = f"failed-{ident}"
    failure = state.get(failure_key)
    score = state.pop(f"graded-{ident}", None)
    if busy:
        state[key] = grades[ident][1]
    elif failure:
        state[key] = failure[0]
    elif score is not None:
        state[key] = ""
    with st.container(key=f"writing_editor-{ident}"):
        answer = st.text_area("Your response", key=key, height=330 if task["id"] == eiken.SUMMARY else 290,
                              placeholder=f'Write your {task["title"].lower()} here…',
                              max_chars=20000, disabled=busy, persist_state="session",
                              on_change=state.pop, args=(failure_key, None))
        word_counter(answer, task)
        if st.button("Review my writing", type="primary", icon=":material/check_circle:",
                     key=f"review-{ident}", disabled=busy):
            if not eiken.word_count(answer):
                st.warning("Enter an English response before requesting a review.")
            else:
                prefs = store.settings()
                future = submit_grade(store, q, answer, prefs["evaluator_provider"],
                                      prefs["evaluator_model"], key_from(state.nano_key))
                state.pop(failure_key, None)
                grades[ident] = (future, answer)
                st.rerun()
        if failure:
            st.error(failure[1] + " Your response is still here.")
            link("Logs", "View logs", icon=":material/receipt_long:")
        if score is not None:
            st.success(f"Review saved · {score}/{eiken.MAX_SCORE}")
        st.caption("Drafts stay in this session. Reviews send your answer to the selected AI provider.")


def writing_practice(store, q, task, grades, link):
    scope = task["id"]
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
    attempts = q["attempts"]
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

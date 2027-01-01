"""Grade 1 overview, area navigation and shared practice panes."""
import streamlit as st

import grade1 as g
import writing_ui
from practice_ui import choice_practice, listening_settings, speaking_practice
from store import timestamp


def structure(link, areas, *, interview=False):
    widths = [1.5, 2.25, 3.5, 1, 1.55]
    headings = ["Skill area", "Task", "Format", "Time" if interview else "Items",
                "Response" if interview else "Response type"]
    stage = 2 if interview else 1
    with st.container(key=f"outline-{stage}"):
        with st.container(key=f"outline-heading-{stage}"):
            for col, heading in zip(st.columns(widths, gap="small", wrap=False), headings):
                col.markdown(f"**{heading}**")
        for area in areas:
            name, icon = g.AREAS[area]
            for index, task in enumerate(g.tasks_in(area)):
                group = "start" if not index else "more"
                with st.container(key=f'outline-row-{group}-{task["id"]}'):
                    skill, title, detail, count, response = st.columns(
                        widths, vertical_alignment="center", gap="small", wrap=False)
                    if index == 0:
                        with skill:
                            link("Study", name, area, icon=f":material/{icon}:", width="stretch")
                    with title:
                        link("Study", task["title"], task["id"], width="stretch")
                    detail.markdown(task["format"])
                    suffix = "" if interview else (" item" if task["count"] == 1 else " items")
                    count.markdown(f'{task["count"]}<span class="unit-mobile">{suffix}</span>',
                                   unsafe_allow_html=True)
                    response.markdown(task["response"])


def overview(link):
    st.header("Overview of test structure", anchor=False)
    st.caption("Select a skill area to browse or a task to practice. Item counts refer to the full exam.")
    with st.container(horizontal=True, vertical_alignment="center"):
        st.subheader("First stage", anchor=False, width="content")
        st.caption("Reading and Writing · 100 min combined　 /　 Listening · about 35 min")
    structure(link, ["reading", "writing", "listening"])
    st.caption("Topics include daily life, society, the arts, education, history, the natural world, "
               "health, technology, business and public affairs.")
    with st.container(horizontal=True, vertical_alignment="center"):
        st.subheader("Second stage", anchor=False, width="content")
        st.caption("English interview · about 10 min　 /　 2 examiners")
    structure(link, ["speaking"], interview=True)
    st.caption("Examiners assess the short speech, interaction, grammar and vocabulary, and pronunciation.")


def area_page(store, area, link):
    st.header(g.AREAS[area][0], anchor=False)
    with st.container(key="hierarchy"):
        for task in g.tasks_in(area):
            scope = task["id"]
            stats = store.stats(scope)
            with st.container(border=True, key=f"hierarchy-row-{scope}"):
                left, right = st.columns([6, 3], vertical_alignment="center")
                with left:
                    link("Study", task["title"], scope, width="stretch",
                         icon=":material/chevron_right:", icon_position="right")
                    st.caption(task["instruction"])
                with right:
                    values = [("Saved", stats["questions"]), ("Attempts", stats["attempts"])]
                    if stats["average_score"] is not None:
                        maximum = 32 if area == "writing" else task["size"]
                        values.append(("Average", f'{stats["average_score"]:g}/{maximum}'))
                    cells = "".join(f"<span>{label}<b>{value}</b></span>" for label, value in values)
                    st.markdown(f'<div class="prepfox-stats prepfox-row-stats">{cells}</div>',
                                unsafe_allow_html=True)


def practice(store, scope, question_id, grades, link, question_actions, bookmark, delete):
    if not scope:
        overview(link)
        return
    task = g.TASKS.get(scope)
    area = task["area"] if task else scope
    name = g.AREAS[area][0]
    with st.container(horizontal=True, key="breadcrumbs", vertical_alignment="center", gap="small"):
        link("Study", "Grade 1")
        st.markdown("/", width="content")
        if task:
            link("Study", name, area)
            st.markdown(f'/ &nbsp; {task["title"]}', width="content")
        else:
            st.markdown(name, width="content")
    if not task:
        area_page(store, area, link)
        return

    with st.container(horizontal=True, vertical_alignment="bottom"):
        with st.container():
            suffix = f' · {task["response"]}' if area == "writing" else ""
            st.header(task["title"] + suffix, anchor=False)
            st.write(task["instruction"])
        with st.container(width="content"):
            question_actions(scope)
    questions = store.questions(scope, include_attempts=True)
    if not questions:
        st.info("Generate a prompt to start practicing.")
        return
    # Stable per-task numbers order questions created in the same second.
    # History and bookmark links can put one question first without hiding others.
    questions.sort(key=lambda q: (q["id"] == question_id, q["number"]), reverse=True)
    if question_id != questions[0]["id"]:
        st.query_params["q"] = questions[0]["id"]
    if area == "listening":
        listening_settings()
    with st.container(key="skill_question_list"):
        for q in questions:
            with st.container(border=True, key=f'question-pane-{q["id"]}'):
                with st.container(horizontal=True, vertical_alignment="center",
                                  key=f'question-heading-{q["id"]}'):
                    with st.container():
                        st.subheader(f'{task["title"]} #{q["number"]}', anchor=False)
                        source = "Original sample" if q["provider"] == "Sample" else q["model"]
                        st.caption(f'{timestamp(q["created"])} JST · {source}')
                    bookmark(q)
                if area == "writing":
                    writing_ui.writing_practice(store, q, task, grades, link)
                elif area == "speaking":
                    speaking_practice(store, q)
                else:
                    choice_practice(store, q, task)
                delete(q, q["id"] in grades)
    if area == "writing":
        writing_ui.live_word_counts()

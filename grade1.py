"""Grade 1 catalogue. Exam totals and the size of one practice set are distinct."""
import re

from learning import object_schema, request_json, required_text
from providers import ResponseFormatError

GUIDE = "https://www.eiken.or.jp/eiken/en/grades/grade_1/"
AREAS = {
    "reading": ("Reading", "menu_book"),
    "writing": ("Writing", "edit_note"),
    "listening": ("Listening", "headphones"),
    "speaking": ("Speaking", "mic"),
}
SENTENCE = "eiken1.reading.sentence"
GAPS = "eiken1.reading.gaps"
PASSAGE = "eiken1.reading.passage"
EXTENDED = "eiken1.reading.extended"
SUMMARY = "eiken1.summary"  # Retain the original writing URLs and saved skill IDs.
ESSAY = "eiken1.essay"
DIALOGUE = "eiken1.listening.dialogue"
MONOLOGUE = "eiken1.listening.monologue"
REAL_LIFE = "eiken1.listening.real-life"
INTERVIEW = "eiken1.listening.interview"
CONVERSATION = "eiken1.speaking.conversation"
SPEECH = "eiken1.speaking.speech"
FOLLOW_UP = "eiken1.speaking.questions"


def task(ident, area, part, title, description, count, instruction, *, size=1, response="4 options", **extra):
    return dict(id=ident, area=area, part=part, title=title, format=description, count=count,
                instruction=instruction, size=size, response=response, **extra)


TASKS = {item["id"]: item for item in (
    task(SENTENCE, "reading", 1, "Sentence completion", "Short texts with one missing word or phrase", 22,
         "Choose the word or phrase that best completes the text."),
    task(GAPS, "reading", 2, "Gap fill", "Two passages with three gaps each", 6,
         "Read the passage and choose the best option for each numbered gap.", size=3),
    task(PASSAGE, "reading", 3, "Passage Q&A", "One passage with three questions", 3,
         "Read the passage and choose one answer for each question.", size=3),
    task(EXTENDED, "reading", 3, "Extended passage Q&A", "One longer text with four questions", 4,
         "Use evidence from the extended passage to answer all four questions.", size=4),
    task(SUMMARY, "writing", 4, "English Summary", "Summarize an article in your own words", 1,
         "Summarize the article in your own words. Include the main ideas and leave out your opinion.",
         words=(90, 110), response="90–110 words",
         criteria="Cover the central issue, the proposed response and its limitations accurately. "
                  "Paraphrase, preserve the author's perspective and add no personal opinions or outside claims."),
    task(ESSAY, "writing", 5, "English Composition", "Develop an argument with three reasons", 1,
         "State your position and support it with three reasons. Include an introduction, a body and a conclusion.",
         words=(200, 240), response="200–240 words",
         criteria="Accept either position. Look for a clear thesis, three distinct reasons developed with "
                  "evidence or examples, logical transitions and a conclusion consistent with the thesis."),
    task(DIALOGUE, "listening", 1, "Dialogue Q&A", "Ten conversations, one question each", 10,
         "Listen to the conversation and the question. Choose the best answer."),
    task(MONOLOGUE, "listening", 2, "Monologue Q&A", "Five short talks, two questions each", 10,
         "Listen to the talk, then answer both questions.", size=2),
    task(REAL_LIFE, "listening", 3, "Real-life listening", "Five situations with a printed question", 5,
         "Read the situation and question first. Then listen and decide what to do."),
    task(INTERVIEW, "listening", 4, "Long interview Q&A", "One interview with two questions", 2,
         "Listen for the speaker's views and reasoning. Answer both questions.", size=2),
    task(CONVERSATION, "speaking", 1, "Conversation", "Talk informally with the examiners", "1 min",
         "Answer the opening question aloud, then respond to the follow-up.", response="Conversation"),
    task(SPEECH, "speaking", 2, "Short speech", "Choose one of five topics and prepare for 1 min", "1 + 2 min",
         "Choose one topic. Prepare for one minute, then give a two-minute speech.", response="2 min speech"),
    task(FOLLOW_UP, "speaking", 3, "Q&A", "Discuss the topic and defend your ideas", "4 min",
         "Respond aloud to the examiner's questions about your speech. Use reasons and examples.", response="Discussion"),
)}


def tasks_in(area):
    return [t for t in TASKS.values() if t["area"] == area]


def label(t):
    area = AREAS[t["area"]][0]
    return f'{area} · {t["title"]}'


TEXT = {"type": "string"}
STRINGS = {"type": "array", "items": TEXT}
ITEM = object_schema({"stem": TEXT, "options": STRINGS, "correct": {"type": "integer"}, "explanation": TEXT})
ITEMS = {"type": "array", "items": ITEM}
CARD = object_schema({"topic": TEXT, "questions": STRINGS})

# Keep provider schemas small. The same validator checks bundled and generated sets.
SPECS = {
    SENTENCE: "One or two natural sentences testing advanced vocabulary. Mark exactly one gap with [1]. "
              "Use 'Gap 1' as the stem. In pronunciation, give only the American English IPA of the "
              "correct word or full phrase as used in this specific sentence. Include lexical stress "
              "for multisyllabic words, between forward slashes, for example /əˈleɪ/. "
              "Keep the pronunciation out of the question, options and explanation.",
    GAPS: "A coherent 220–320 word passage. Mark gaps [1], [2], [3] in order. Use Gap 1, Gap 2 and Gap 3 as stems.",
    PASSAGE: "A 350–480 word passage. Test detail, inference and the author's purpose.",
    EXTENDED: "A 550–750 word passage. Test argument, evidence, inference and the author's purpose.",
    DIALOGUE: "A natural dialogue with at least four turns. Ask about an implication or decision.",
    MONOLOGUE: "A 140–220 word lecture, report or announcement. Ask two distinct questions.",
    REAL_LIFE: "Put a short second-person situation in question. Write a practical question as the stem. "
               "Give constraints in the situation that select exactly one option after hearing the announcement.",
    INTERVIEW: "A 350–550 word interview with at least six turns. Ask about the guest's reasoning and experience.",
    CONVERSATION: "Put a friendly opening question in question and a related follow-up in followup.",
    SPEECH: "Put a brief title in question. Create a topic card with five distinct debatable topics. "
            "Give four challenging examiner questions for each topic, covering trade-offs and counterarguments.",
    FOLLOW_UP: "Put a debatable speech topic in question. Give four examiner questions on that topic in questions.",
}


def fields(skill):
    if skill == SENTENCE:
        return {"items": ITEMS, "pronunciation": TEXT}
    if skill == CONVERSATION:
        return {"followup": TEXT}
    if skill == SPEECH:
        return {"topics": {"type": "array", "items": CARD}}
    if skill == FOLLOW_UP:
        return {"questions": STRINGS}
    if TASKS[skill]["area"] == "listening":
        return {"transcript": TEXT, "items": ITEMS}
    return {"items": ITEMS}


def require(condition):
    if not condition:
        raise ResponseFormatError("Invalid Grade 1 exercise format.", "invalid_exercise")


def strings(values, count):
    require(isinstance(values, list) and len(values) == count)
    texts = [required_text(value, "option", 600) for value in values]
    require(len({text.casefold() for text in texts}) == count)
    return texts


def validate(skill, result):
    """Return a public question body and structured answer data for the JSON store."""
    require(isinstance(result, dict) and set(result) == {"question", *fields(skill)})
    body = required_text(result["question"], "question", 10000)
    if skill == CONVERSATION:
        return body, {"followup": required_text(result["followup"], "followup", 600)}
    if skill == FOLLOW_UP:
        return body, {"questions": strings(result["questions"], 4)}
    if skill == SPEECH:
        topics = result["topics"]
        require(isinstance(topics, list) and len(topics) == 5)
        require(all(isinstance(t, dict) and set(t) == {"topic", "questions"} for t in topics))
        names = strings([t["topic"] for t in topics], 5)
        return body, {"topics": [{"topic": name, "questions": strings(t["questions"], 4)}
                                 for name, t in zip(names, topics)]}

    task = TASKS[skill]
    size = task["size"]
    if skill in (SENTENCE, GAPS):
        require(re.findall(r"\[(\d+)\]", body) == [str(i+1) for i in range(size)])
    if skill in (GAPS, PASSAGE, EXTENDED):
        require(len(body.split()) >= {GAPS: 110, PASSAGE: 200, EXTENDED: 400}[skill])
    ref = {"items": []}
    if skill == SENTENCE:
        ipa = required_text(result["pronunciation"], "pronunciation", 240)
        require(re.fullmatch(r"/[^/\r\n]+/", ipa) and any(ch.isalpha() for ch in ipa))
        ref["pronunciation"] = ipa
    if task["area"] == "listening":
        transcript = required_text(result["transcript"], "transcript", 6000)
        require(30 <= len(transcript.split()) <= 800 and len(transcript.splitlines()) <= 60)
        if skill in (DIALOGUE, INTERVIEW):
            turns = [s.strip() for s in transcript.splitlines() if s.strip()]
            require(len(turns) >= (6 if skill == INTERVIEW else 4))
            require(all(line.startswith("AB"[i % 2] + ": ") for i, line in enumerate(turns)))
        if skill == INTERVIEW:
            require(len(transcript.split()) >= 250)
        ref["transcript"] = transcript
    items = result["items"]
    require(isinstance(items, list) and len(items) == size)
    for item in items:
        require(isinstance(item, dict) and set(item) == set(ITEM["properties"]))
        index = item["correct"]
        require(type(index) is int and 1 <= index <= 4)
        ref["items"].append(dict(stem=required_text(item["stem"], "stem", 600),
                                 options=strings(item["options"], 4), correct=index,
                                 explanation=required_text(item["explanation"], "explanation", 1600)))
    return body, ref


def generate(task, provider, model, key, previous, question_id):
    skill = task["id"]
    instructions = SPECS[skill]
    if task["area"] == "listening":
        instructions += " Put only the spoken material in transcript. Keep questions out of the transcript."
        if skill != REAL_LIFE:
            instructions += " Use a short neutral title as question. Do not reveal the answer."
        if skill in (DIALOGUE, INTERVIEW):
            instructions += " Put each turn on a new line, strictly alternating A: and B: followed by a space."
    if task["area"] != "speaking":
        instructions += (f" Supply exactly {task['size']} items. Each has a stem and four distinct, plausible "
                         "options without number prefixes. Give the one correct option number from 1 to 4. "
                         "Vary its position. Explain it using precise evidence or language cues.")

    def check(result):
        body, ref = validate(skill, result)
        if body.casefold() in {p.casefold() for p in previous}:
            raise ResponseFormatError("Repeated exercise.", "duplicate_prompt")
        return body, ref

    return request_json(provider, model,
        "Create a single original English practice set for EIKEN Grade 1. Use advanced English, "
        "avoid reproducing past papers and avoid invented citations. Put the stimulus in question. "
        f"{instructions} Avoid repeating earlier exercises.",
        {"skill": task, "avoid_repeating": list(previous)[:10]}, key,
        operation="generation", schema=object_schema({"question": TEXT, **fields(skill)}),
        validate=check, question_id=question_id)

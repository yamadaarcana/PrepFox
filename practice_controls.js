// Streamlit mounts the controls in a private DOM. Prompt data is never executable.
export default function ({ parentElement, data }) {
  const start = parentElement.querySelector("#start");
  const reset = parentElement.querySelector("#reset");
  const status = parentElement.querySelector("#status");
  const show = message => { status.textContent = message; };

  if (data.phases) {
    const phases = data.phases;
    let timer, deadline;
    const display = (name, seconds) => {
      show(name + " · " + Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0"));
    };
    function update() {
      let elapsed = (Date.now() - deadline) / 1000;
      for (const [name, duration] of phases) {
        if (elapsed < duration) {
          display(name, Math.ceil(duration - elapsed));
          return;
        }
        elapsed -= duration;
      }
      clearInterval(timer);
      start.disabled = false;
      show("Time is up");
    }
    start.textContent = "Start timer";
    reset.textContent = "Reset";
    start.onclick = () => {
      deadline = Date.now();
      start.disabled = true;
      update();
      timer = setInterval(update, 250);
    };
    reset.onclick = () => {
      clearInterval(timer);
      start.disabled = false;
      display(...phases[0]);
    };
    reset.onclick();
    return () => clearInterval(timer);
  }

  const synth = window.speechSynthesis;
  const unavailable = data.pronunciation ? "Voice unavailable in this browser."
                                         : "Audio unavailable. Open the transcript below.";
  start.textContent = data.pronunciation ? "Listen" : "Play audio";
  if (data.pronunciation) {
    start.setAttribute("aria-label", "Listen to " + data.script);
    reset.hidden = true;
  }
  reset.textContent = "Stop";
  reset.disabled = true;
  if (!synth || !window.SpeechSynthesisUtterance) {
    start.disabled = true;
    show(unavailable);
    return;
  }
  // Split long turns to prevent browser limits from cutting off the interview.
  const parts = [];
  function add(line, voice) {
    for (const text of line.match(/[^.!?]+[.!?]+|[^.!?]+$/g) || []) {
      if (text.trim()) parts.push([text.trim(), voice]);
    }
  }
  for (const line of data.script.split(/\n/)) {
    add(line.replace(/^[AB]:\s*/, ""), line.startsWith("B:") ? 1 : 0);
  }
  data.questions.forEach((question, i) => add("Question " + (i + 1) + ". " + question, 0));
  let active;
  function stop(message) {
    const playing = active;
    active = null;
    if (playing) synth.cancel();
    reset.disabled = true;
    start.disabled = false;
    show(message);
  }
  function speak(index) {
    if (index === parts.length) {
      stop(data.pronunciation ? "" : "Finished");
      return;
    }
    const [text, speaker] = parts[index];
    const voices = synth.getVoices().filter(v => /^en\b/i.test(v.lang));
    const line = new SpeechSynthesisUtterance(text);
    active = line;
    line.lang = "en-US";
    if (data.pronunciation) {
      const american = voices.find(v => /^en[-_]US$/i.test(v.lang));
      if (american) line.voice = american;
      line.rate = 0.85;
    } else if (voices.length) line.voice = voices[speaker % voices.length];
    if (voices.length < 2 && speaker === 1) line.pitch = 1.17;
    line.onend = () => { if (active === line) speak(index + 1); };
    line.onerror = () => {
      if (active === line) stop(unavailable);
    };
    synth.speak(line);
  }
  start.onclick = () => {
    start.disabled = true;
    reset.disabled = false;
    show("Playing");
    speak(0);
  };
  reset.onclick = () => stop("Stopped");
  return () => stop("");
}

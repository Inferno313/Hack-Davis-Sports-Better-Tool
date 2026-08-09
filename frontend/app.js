// Daybreak frontend: schedules a local 5:45am alarm (server-configured), fetches
// the briefing, speaks it with the Web Speech API, and supports voice follow-ups.
// No native app, no push infrastructure — this tab (or a pinned/kiosk window) just
// needs to stay open through the night for the alarm to fire.

const API = "/api";
const PLAYED_KEY = "daybreak_last_played_date";

const els = {
  clock: document.getElementById("clock"),
  headline: document.getElementById("headline"),
  sleepStats: document.getElementById("sleepStats"),
  intensityRow: document.getElementById("intensityRow"),
  taskList: document.getElementById("taskList"),
  calendarList: document.getElementById("calendarList"),
  carryOverCard: document.getElementById("carryOverCard"),
  carryOverList: document.getElementById("carryOverList"),
  status: document.getElementById("status"),
  transcript: document.getElementById("transcript"),
  playBtn: document.getElementById("playBtn"),
  micBtn: document.getElementById("micBtn"),
  refreshBtn: document.getElementById("refreshBtn"),
  queryForm: document.getElementById("queryForm"),
  queryInput: document.getElementById("queryInput"),
};

let currentBriefing = null;

// ---------- clock ----------
function tickClock() {
  els.clock.textContent = new Date().toLocaleTimeString();
}
setInterval(tickClock, 1000);
tickClock();

// ---------- status helper ----------
function setStatus(text) {
  els.status.textContent = text;
}

// ---------- speech synthesis ----------
function speak(text) {
  if (!("speechSynthesis" in window)) {
    setStatus("This browser doesn't support speech synthesis — showing text only.");
    return;
  }
  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.rate = 1.0;
  utterance.onstart = () => setStatus("Speaking…");
  utterance.onend = () => setStatus("");
  window.speechSynthesis.speak(utterance);
}

// ---------- rendering ----------
function statBlock(label, value) {
  const div = document.createElement("div");
  div.className = "stat";
  div.innerHTML = `<span class="label">${label}</span><span class="value">${value}</span>`;
  return div;
}

function render(briefing) {
  currentBriefing = briefing;
  els.headline.textContent = briefing.headline;

  els.sleepStats.innerHTML = "";
  const s = briefing.sleep;
  els.sleepStats.append(
    statBlock("Sleep", `${s.total_sleep_hours ?? "–"}h`),
    statBlock("Sleep Score", s.sleep_score ?? "–"),
    statBlock("Readiness", s.readiness_score ?? "–"),
    statBlock("HRV", s.hrv_avg_ms ? `${Math.round(s.hrv_avg_ms)}ms` : "–")
  );

  els.intensityRow.innerHTML =
    `<span class="intensity-pill">${briefing.recommended_training_intensity}</span> ` +
    `<span class="task-meta">${briefing.training_rationale}</span>`;

  els.taskList.innerHTML = "";
  (briefing.tasks || []).forEach((t) => {
    const li = document.createElement("li");
    li.innerHTML = `<strong>${t.title}</strong><br><span class="task-meta">${t.category} · ${t.priority}${
      t.suggested_time ? " · " + t.suggested_time : ""
    }</span>`;
    els.taskList.appendChild(li);
  });
  if (!briefing.tasks || briefing.tasks.length === 0) {
    els.taskList.innerHTML = '<li class="task-meta">No tasks generated.</li>';
  }

  els.calendarList.innerHTML = "";
  (briefing.calendar_events || []).forEach((e) => {
    const li = document.createElement("li");
    const start = new Date(e.start);
    const time = e.all_day ? "All day" : start.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
    li.innerHTML = `<strong>${e.title}</strong><br><span class="task-meta">${time}${e.location ? " · " + e.location : ""}</span>`;
    els.calendarList.appendChild(li);
  });
  if (!briefing.calendar_events || briefing.calendar_events.length === 0) {
    els.calendarList.innerHTML = '<li class="task-meta">Nothing on the calendar.</li>';
  }

  const carry = briefing.project_carry_over || [];
  els.carryOverCard.hidden = carry.length === 0;
  els.carryOverList.innerHTML = "";
  carry.forEach((c) => {
    const li = document.createElement("li");
    li.innerHTML = `<strong>${c.project_name}</strong><br><span class="task-meta">${c.next_step}</span>`;
    els.carryOverList.appendChild(li);
  });
}

// ---------- briefing fetch ----------
async function fetchBriefing(force = false) {
  setStatus(force ? "Regenerating briefing…" : "Fetching this morning's briefing…");
  const resp = await fetch(`${API}/briefing/today${force ? "?force=true" : ""}`);
  if (!resp.ok) {
    const body = await resp.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed (${resp.status})`);
  }
  return resp.json();
}

async function playBriefing({ force = false, andSpeak = true } = {}) {
  try {
    const briefing = await fetchBriefing(force);
    render(briefing);
    setStatus("");
    if (andSpeak) speak(briefing.spoken_script);
    localStorage.setItem(PLAYED_KEY, new Date().toDateString());
  } catch (err) {
    setStatus(`Couldn't load briefing: ${err.message}`);
  }
}

// ---------- follow-up queries (voice + text) ----------
function appendExchange(question, answer) {
  const div = document.createElement("div");
  div.className = "exchange";
  div.innerHTML = `<div class="q">You: ${question}</div><div class="a">Daybreak: ${answer}</div>`;
  els.transcript.prepend(div);
}

async function submitQuery(question) {
  if (!question.trim()) return;
  setStatus("Thinking…");
  try {
    const resp = await fetch(`${API}/agent/query`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });
    if (!resp.ok) {
      const body = await resp.json().catch(() => ({}));
      throw new Error(body.detail || `Request failed (${resp.status})`);
    }
    const data = await resp.json();
    appendExchange(question, data.answer);
    speak(data.answer);
  } catch (err) {
    setStatus(`Couldn't get an answer: ${err.message}`);
  }
}

els.queryForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const q = els.queryInput.value;
  els.queryInput.value = "";
  submitQuery(q);
});

els.playBtn.addEventListener("click", () => playBriefing({ force: false }));
els.refreshBtn.addEventListener("click", () => playBriefing({ force: true }));

// ---------- speech recognition (voice follow-ups) ----------
const SpeechRecognitionImpl = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognizer = null;
let listening = false;

if (SpeechRecognitionImpl) {
  recognizer = new SpeechRecognitionImpl();
  recognizer.continuous = false;
  recognizer.interimResults = false;
  recognizer.onresult = (event) => {
    const transcriptText = event.results[0][0].transcript;
    submitQuery(transcriptText);
  };
  recognizer.onend = () => {
    listening = false;
    els.micBtn.classList.remove("listening");
    els.micBtn.textContent = "🎙 Ask a Follow-up";
  };
  recognizer.onerror = () => {
    setStatus("Didn't catch that — try again or type your question.");
  };

  els.micBtn.addEventListener("click", () => {
    if (listening) {
      recognizer.stop();
      return;
    }
    listening = true;
    els.micBtn.classList.add("listening");
    els.micBtn.textContent = "● Listening…";
    setStatus("Listening…");
    recognizer.start();
  });
} else {
  els.micBtn.disabled = true;
  els.micBtn.title = "Speech recognition isn't supported in this browser — use the text box instead.";
}

// ---------- 5:45am alarm scheduling ----------
function getPartsInTZ(date, timeZone) {
  const fmt = new Intl.DateTimeFormat("en-US", {
    timeZone,
    hourCycle: "h23",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
  const parts = Object.fromEntries(fmt.formatToParts(date).map((p) => [p.type, p.value]));
  return { hour: Number(parts.hour), minute: Number(parts.minute), second: Number(parts.second) };
}

function msUntilNextAlarm(briefingTime, timeZone) {
  const [targetHour, targetMinute] = briefingTime.split(":").map(Number);
  const now = getPartsInTZ(new Date(), timeZone);
  const nowMs = (now.hour * 3600 + now.minute * 60 + now.second) * 1000;
  const targetMs = (targetHour * 3600 + targetMinute * 60) * 1000;
  let delta = targetMs - nowMs;
  if (delta <= 0) delta += 24 * 3600 * 1000;
  return delta;
}

async function scheduleAlarm() {
  let config;
  try {
    config = await fetch(`${API}/config/client`).then((r) => r.json());
  } catch {
    config = { briefing_time: "05:45", timezone: Intl.DateTimeFormat().resolvedOptions().timeZone };
  }

  const armNext = () => {
    const delta = msUntilNextAlarm(config.briefing_time, config.timezone);
    const hrs = (delta / 3600000).toFixed(1);
    setStatus(`Next briefing armed for ${config.briefing_time} (${config.timezone}) — in ${hrs}h. Keep this tab open.`);
    setTimeout(() => {
      playBriefing({ force: false });
      armNext(); // reschedule for the following day
    }, delta);
  };

  armNext();

  // If we're loading the page shortly after the alarm should have fired today
  // (e.g. tab was closed overnight), catch up immediately instead of waiting 24h.
  const lastPlayed = localStorage.getItem(PLAYED_KEY);
  if (lastPlayed !== new Date().toDateString()) {
    const delta = msUntilNextAlarm(config.briefing_time, config.timezone);
    if (delta > 23 * 3600 * 1000) {
      // We're past today's alarm time and haven't played yet today — catch up now.
      playBriefing({ force: false });
    }
  }
}

scheduleAlarm();

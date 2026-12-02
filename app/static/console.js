"use strict";

const $ = (id) => document.getElementById(id);
const pageSize = 25;
const replayWindow = 200;
const logLimit = 30;
const state = {
  replay: null,
  missions: [],
  timeline: [],
  timelineMission: null,
  viewedFrame: null,
  following: true,
  searchOffset: 0,
  searchFilters: {},
  searchRevision: 0,
  evidenceFilter: null,
  asOf: null,
  zoneRevision: 0,
  context: null,
  replayBusy: false,
  asked: false,
  seekTime: null,
  videoSyncPending: false,
};

const labels = {
  SIMULATED: "Simulation",
  VIDEO_OFFLINE: "Video replay · indexing only",
  CACHED_VLM: "Cached inference",
  LIVE_VLM: "Local AI · live inference",
  VLM: "VLM inference",
  DERIVED: "Derived frame record",
  SKIPPED: "Skipped · indexed only",
  SKIPPED_QUALITY: "Skipped · inadequate image quality",
  SYNCED_SIMULATED: "Synced · simulated",
  OUT_OF_TOLERANCE: "Outside tolerance",
  LANGCHAIN_OFFLINE: "LangChain tools · offline routing",
  DETERMINISTIC_OFFLINE: "Deterministic offline",
  LLM_ROUTED_LANGCHAIN: "LLM routing · LangChain tools",
  PRESENT: "Observed",
  NOT_DETECTED: "Not detected",
  UNKNOWN: "Unknown",
  CONFLICTING: "Conflicting",
  STALE: "Stale",
  SUPPORTED: "Supported",
  INSUFFICIENT: "Insufficient evidence",
  CONTRADICTED: "Contradicted",
};

function title(value) {
  if (value == null || value === "") return "—";
  const key = String(value).toUpperCase();
  if (Object.hasOwn(labels, key)) return labels[key];
  const text = String(value).replaceAll("_", " ");
  return text.charAt(0).toUpperCase() + text.slice(1).toLowerCase();
}

function node(tag, value, className) {
  const element = document.createElement(tag);
  if (value != null) element.textContent = value;
  if (className) element.className = className;
  return element;
}

function write(id, value) {
  const element = $(id);
  if (element.textContent !== String(value)) element.textContent = value;
}

function notice(id, message) {
  write(id, message || "");
  $(id).hidden = !message;
}

function empty(parent, message) {
  parent.replaceChildren(node("p", message, "empty"));
}

function utc(value) {
  return value ? String(value).replace("T", " ").replace(/(?:Z|\+00:00)$/, "") + " UTC" : "—";
}

function sourceTime(value) {
  return value ? new Date(value + "Z").toISOString() : "";
}

function clock(offset) {
  if (!Number.isFinite(offset)) return "—";
  const minutes = Math.floor(offset / 60000);
  const seconds = ((offset % 60000) / 1000).toFixed(2).padStart(5, "0");
  return minutes + ":" + seconds;
}

function statusTag(kind) {
  const classes = {
    PRESENT: "supported",
    NOT_DETECTED: "supported",
    SUPPORTED: "supported",
    UNKNOWN: "review",
    STALE: "review",
    CONFLICTING: "review",
    INSUFFICIENT: "review",
    CONTRADICTED: "alert",
    REVIEW_REQUIRED: "review",
  };
  return node("span", title(kind), "state " + (Object.hasOwn(classes, kind) ? classes[kind] : ""));
}

function table(headers, rows) {
  const container = node("div", null, "scroll-table");
  container.tabIndex = 0;
  container.setAttribute("role", "region");
  container.setAttribute("aria-label", headers.join(", "));
  const element = node("table");
  const head = element.createTHead().insertRow();
  headers.forEach((label) => {
    const cell = node("th", label, "nowrap");
    cell.scope = "col";
    head.append(cell);
  });
  const body = element.createTBody();
  rows.forEach((row) => {
    const line = body.insertRow();
    row.forEach((value) => {
      const cell = line.insertCell();
      if (value instanceof Node) cell.append(value);
      else cell.textContent = value ?? "—";
    });
  });
  container.append(element);
  return container;
}

function refs(ids, kind = "evidence") {
  const links = node("div", null, "evidence");
  const unique = [...new Set(ids || [])].filter((id) => Number.isSafeInteger(id) && id > 0);
  unique.forEach((id) => {
    const label = kind === "frame" ? "Frame" : "Evidence";
    const anchor = node("a", label + " " + id);
    anchor.href = "#" + kind + "-" + id;
    links.append(anchor);
  });
  if (!unique.length) links.append(node("span", "—", "meta"));
  return links;
}

async function api(path, { query, body, method = "GET" } = {}) {
  const params = new URLSearchParams();
  Object.entries(query || {}).forEach(([key, value]) => {
    if (value != null && value !== "") params.set(key, value);
  });
  const url = "/api/" + path + (params.size ? "?" + params : "");
  const response = await fetch(url, {
    method,
    cache: "no-store",
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
    signal: AbortSignal.timeout(15000),
  });
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail;
    throw new Error(typeof detail === "string" ? detail : "Request failed (" + response.status + ").");
  }
  return response.json();
}

function updateSelect(select, options, fallback) {
  const selected = select.value;
  select.replaceChildren(...options.map(({ value, label }) => new Option(label, value)));
  select.value = options.some(({ value }) => value === selected) ? selected : fallback;
}

async function loadFixtures() {
  const fixtures = await api("fixtures");
  updateSelect($("fixture"), fixtures.map((item) => ({
    value: item.id,
    label: item.label + " · " + title(item.mode),
  })), fixtures[0]?.id || "");
  if (!fixtures.length) $("fixture").append(new Option("No replay sources", ""));
  updateReplayControls();
}

async function loadMissions() {
  const missions = await api("missions");
  if (JSON.stringify(missions) === JSON.stringify(state.missions)) return;
  state.missions = missions;
  const options = missions.map((mission) => ({
    value: mission.id,
    label: mission.id + " · " + title(mission.mode),
  }));
  const all = [{ value: "", label: "All missions" }, ...options];
  updateSelect($("search-form").elements.mission_id, all, "");
  updateSelect($("ask-mission"), all, "");
  updateSelect($("summary-mission"), [{ value: "", label: "Select a mission" }, ...options], "");
  if (!$("summary-mission").value && state.replay?.mission_id) {
    $("summary-mission").value = state.replay.mission_id;
  }
  $("summarize").disabled = !$("summary-mission").value;
  if (state.viewedFrame) renderFrame(state.viewedFrame);
}

function updateReplayControls() {
  const isRunning = state.replay?.state === "RUNNING";
  const ready = state.replay && !state.replayBusy;
  const hasFixtures = Boolean($("fixture").options[0]?.value);
  $("fixture").disabled = !hasFixtures || !ready || isRunning;
  $("speed").disabled = !ready || isRunning;
  $("start").disabled = !ready || isRunning || !$("fixture").value;
  $("stop").disabled = !ready || !isRunning;
}

function applyReplay(replay) {
  const old = state.replay;
  const missionChanged = old?.mission_id !== replay.mission_id;
  state.replay = replay;
  if (missionChanged) {
    state.following = true;
    state.timeline = [];
    state.timelineMission = replay.mission_id;
  }
  const progress = replay.total != null
    ? replay.processed + " / " + replay.total + " frames"
    : (replay.processed ? replay.processed + " indexed frames" : "");
  write("replay-state", [
    replay.state === "IDLE" ? "Replay idle" : title(replay.state),
    replay.mission_id,
    progress,
  ].filter(Boolean).join(" · "));
  notice("replay-error", replay.error);
  updateReplayControls();

  if (state.following && (missionChanged || old?.latest_frame?.id !== replay.latest_frame?.id)) {
    renderFrame(replay.latest_frame);
  }
  return missionChanged || old?.processed !== replay.processed || old?.state !== replay.state;
}

function loadVideo(rawUrl) {
  const video = $("video");
  let path = "";
  if (typeof rawUrl === "string" && rawUrl.startsWith("/") && !rawUrl.startsWith("//")) {
    try {
      const url = new URL(rawUrl, location.href);
      if (url.origin === location.origin) path = url.pathname + url.search;
    } catch {
      path = "";
    }
  }
  if ((video.getAttribute("src") || "") !== path) {
    notice("video-error");
    state.seekTime = null;
    video.pause();
    if (path) video.src = path;
    else video.removeAttribute("src");
    video.load();
  }
  video.hidden = !path;
}

function renderFrame(frame, seek = false) {
  state.viewedFrame = frame || null;
  const mission = state.missions.find(({ id }) => id === frame?.mission_id);
  const activeReplay = frame?.mission_id === state.replay?.mission_id ? state.replay : null;
  const mode = mission?.mode || activeReplay?.mode || frame?.source_kind;
  loadVideo(mission?.video_url || activeReplay?.video_url);
  write("mode", mode ? title(mode) : "No frame selected");
  write("frame-position", frame ? "Frame " + frame.frame_number + " · " + clock(frame.offset_ms) : "Frame viewer");
  const fallback = frame ? "No description available for this frame." : "Start a replay or open an indexed frame to view its observation.";
  write("caption", frame?.caption || fallback);
  const provenance = frame ? [
    title(frame.analysis_status), frameSource(frame), frame.model_id,
    frame.viewpoint && "View " + frame.viewpoint,
    Number.isFinite(frame.quality) && "Observation quality " + frame.quality.toFixed(2),
    Number.isFinite(frame.inference_ms) && frame.inference_ms.toFixed(2) + " ms " +
      (frame.inference_mode === "CACHED_VLM" ? "recorded inference" : "inference"),
  ] : [];
  write("frame-provenance", provenance.filter(Boolean).join(" · "));
  const telemetry = [
    ["Source timestamp", utc(frame?.timestamp_utc)],
    ["Zone", frame?.zone == null ? "Unknown" : title(frame.zone)],
    ["Altitude", frame?.altitude == null ? "Unavailable" : frame.altitude + " m"],
    ["Telemetry quality", frame?.telemetry_quality == null ? "Unavailable" : title(frame.telemetry_quality)],
  ];
  const rows = telemetry.map(([label, value]) => {
    const cell = node("div");
    cell.append(node("dt", label), node("dd", value));
    return cell;
  });
  $("telemetry").replaceChildren(...rows);
  $("follow").disabled = state.following || !state.replay?.latest_frame;
  if (seek && Number.isFinite(frame?.offset_ms) && !$("video").hidden) {
    state.seekTime = frame.offset_ms / 1000;
    seekVideo();
  }
}

function frameSource(frame) {
  return title(frame.source_kind === "VLM" && frame.inference_mode ? frame.inference_mode : frame.source_kind);
}

function seekVideo() {
  const video = $("video");
  if (state.seekTime == null || video.readyState === 0) return;
  video.currentTime = state.seekTime;
  state.seekTime = null;
}

async function syncVideoFrame() {
  const video = $("video");
  const mission = state.missions.find(({ id }) => id === state.viewedFrame?.mission_id);
  if (!mission || video.hidden || state.following || state.videoSyncPending) return;
  const position = video.currentTime * 1000;
  const recent = state.timelineMission === mission.id ? state.timeline : [];
  const before = recent.findLast(({ offset_ms }) => offset_ms <= position + 1);
  if (before && position < recent.at(-1).offset_ms) {
    if (before.id !== state.viewedFrame?.id) renderFrame(before);
    updateTimelineControl();
    return;
  }
  if (Math.abs(position - state.viewedFrame.offset_ms) < 1) return;
  const cutoff = Date.parse(mission.start_utc) + Math.floor(position);
  if (!Number.isFinite(cutoff)) return;
  const source = video.getAttribute("src");
  state.videoSyncPending = true;
  try {
    const frames = await api("frames", { query: { mission_id: mission.id, end_utc: new Date(cutoff).toISOString(), limit: 1 } });
    if (video.getAttribute("src") === source && !state.following && frames[0] && frames[0].id !== state.viewedFrame?.id) {
      renderFrame(frames[0]);
      updateTimelineControl();
    }
  } catch (error) {
    notice("video-error", error.message);
  } finally {
    state.videoSyncPending = false;
  }
}

function updateTimelineControl() {
  const timeline = $("timeline");
  const frames = state.timeline;
  timeline.max = Math.max(0, frames.length - 1);
  timeline.disabled = frames.length === 0;
  const index = frames.findIndex((frame) => frame.id === state.viewedFrame?.id);
  timeline.value = index >= 0 ? index : timeline.max;
  timeline.setAttribute("aria-valuetext", frames.length ? String(frames[timeline.value].frame_number) : "None");
}

async function loadTimeline() {
  const replay = state.replay;
  if (!replay?.mission_id || !replay.latest_frame) {
    updateTimelineControl();
    return;
  }
  const frames = await api("frames", { query: { mission_id: replay.mission_id, limit: replayWindow } });
  if (state.replay !== replay) return;
  state.timelineMission = replay.mission_id;
  state.timeline = [...frames].sort((left, right) => left.frame_number - right.frame_number);
  updateTimelineControl();
}

function renderAlerts(alerts) {
  write("alert-count", alerts.length ? (alerts.length === logLimit ? "Latest " : "") + alerts.length + " alerts" : "");
  if (!alerts.length) return empty($("alerts"), "No alerts for the current patrol view.");
  const list = node("ul", null, "alert-list");
  alerts.forEach((alert) => {
    const row = node("li");
    const heading = node("div", null, "incident-heading");
    heading.append(node("h3", title(alert.rule_id)), node("span", title(alert.severity), "state alert"));
    const detail = [alert.zone && title(alert.zone), utc(alert.timestamp_utc), alert.status && title(alert.status)];
    if (Number.isFinite(alert.emission_ms)) detail.push(alert.emission_ms.toFixed(2) + " ms processing");
    row.append(
      heading,
      node("p", alert.reason || "Review the linked evidence."),
      node("p", detail.filter(Boolean).join(" · "), "meta"),
      refs(alert.evidence_ids, "evidence"),
    );
    list.append(row);
  });
  $("alerts").replaceChildren(list);
}

function renderEvents(events) {
  write("event-count", events.length ? (events.length === logLimit ? "Latest " : "") + events.length + " episodes" : "");
  if (!events.length) return empty($("events"), "No events for the current patrol view.");
  const expanded = new Set([...$("events").querySelectorAll("details[open]")].map((detail) => detail.dataset.event));
  const rows = events.map((event) => {
    const when = node("div", null, "nowrap");
    when.append(node("div", utc(event.start_utc)), node("div", utc(event.end_utc), "meta"));
    const location = node("div", title(event.zone));
    location.append(node("div", event.mission_id, "meta"));
    const detail = node("details");
    detail.dataset.event = String(event.id);
    detail.open = expanded.has(detail.dataset.event);
    detail.append(node("summary", "Event " + event.id), refs(event.frame_ids, "frame"), refs(event.evidence_ids));
    return [title(event.category), location, when, statusTag(event.status), detail];
  });
  $("events").replaceChildren(table(["Category", "Zone", "Start / end", "Status", "Frame and evidence links"], rows));
}

async function refreshZones() {
  const request = ++state.zoneRevision;
  notice("memory-error");
  try {
    const zones = await api("zones", { query: { as_of: state.asOf } });
    if (request !== state.zoneRevision) return;
    const clock = zones[0];
    const explicit = clock?.clock_basis === "EXPLICIT_AS_OF" || (!clock?.clock_basis && Boolean(state.asOf));
    const clockName = explicit ? "Selected as-of time" : "Latest indexed source time";
    const asOf = clock?.as_of || state.asOf;
    write("memory-clock", asOf ? clockName + " · " + utc(asOf) : clockName);
    if (!zones.length) return empty($("zones"), "No recorded zone observations at this time.");
    const rows = zones.map((zone) => {
      const subject = node("div", title(zone.zone));
      subject.append(node("div", title(zone.category), "meta"));
      const status = node("div");
      status.append(statusTag(zone.state));
      if (zone.reason) status.append(node("div", zone.reason, "meta"));
      const confirmed = node("div");
      confirmed.append(node("span", utc(zone.last_confirmed_at), "nowrap"));
      if (zone.last_confirmed_evidence_ids?.length && zone.state !== "PRESENT" && zone.state !== "NOT_DETECTED") {
        confirmed.append(refs(zone.last_confirmed_evidence_ids));
      }
      return [subject, status, confirmed, refs(zone.evidence_ids)];
    });
    $("zones").replaceChildren(table(["Zone / category", "Observation state", "Last confirmed", "Evidence"], rows));
  } catch (error) {
    if (request === state.zoneRevision) notice("memory-error", error.message);
  }
}

function renderFrames(frames) {
  if (!frames.length) return empty($("frames"), "No indexed frames match this view.");
  const rows = frames.map((frame) => {
    const opener = node("button", "Frame " + frame.frame_number);
    opener.type = "button";
    opener.addEventListener("click", () => {
      state.following = false;
      renderFrame(frame, true);
      updateTimelineControl();
      $("playback-title").scrollIntoView({ block: "start" });
      $("playback-title").focus({ preventScroll: true });
    });
    const identifiers = node("div", null, "nowrap");
    identifiers.append(opener, node("div", frame.mission_id, "meta"));
    const description = node("div", frame.caption || "No caption", "wrap");
    description.append(node("div", title(frame.analysis_status), "meta"));
    const provenance = node("div", frameSource(frame));
    if (frame.model_id) provenance.append(node("div", frame.model_id, "meta"));
    if (frame.processed_utc) provenance.append(node("div", "Processed " + utc(frame.processed_utc), "meta"));
    const evidence = node("div");
    (frame.observations || []).forEach((observation) => {
      const attributes = Object.entries(observation.attributes || {})
        .filter(([, value]) => typeof value === "string" || typeof value === "number")
        .map(([key, value]) => title(key) + " " + value);
      const detail = [title(observation.category), title(observation.state), ...attributes];
      const entry = node("div", detail.join(" · "), "meta");
      evidence.append(entry, refs([observation.id]));
    });
    if (!evidence.children.length) evidence.textContent = "—";
    const events = (frame.event_ids || []).map((id) => "Event " + id).join(", ");
    return [identifiers, node("span", utc(frame.timestamp_utc), "nowrap"), title(frame.zone), description, provenance, evidence, events || "—"];
  });
  $("frames").replaceChildren(table(["Frame / mission", "Source time", "Zone", "Description", "Provenance", "Observations", "Events"], rows));
}

async function refreshSearch() {
  const request = ++state.searchRevision;
  const filters = state.evidenceFilter || state.searchFilters;
  const offset = state.searchOffset;
  notice("search-error");
  $("observations").setAttribute("aria-busy", "true");
  try {
    const frames = await api("frames", { query: { ...filters, limit: pageSize + 1, offset } });
    if (request !== state.searchRevision) return;
    const page = frames.slice(0, pageSize);
    renderFrames(page);
    write("results-count", page.length ? "Showing " + (offset + 1) + "–" + (offset + page.length) : "No results");
    $("pagination").hidden = offset === 0 && frames.length <= pageSize;
    $("previous-page").disabled = offset === 0;
    $("next-page").disabled = frames.length <= pageSize;
    write("page-position", "Page " + (1 + offset / pageSize));
  } catch (error) {
    if (request === state.searchRevision) notice("search-error", error.message);
  } finally {
    if (request === state.searchRevision) $("observations").removeAttribute("aria-busy");
  }
}

async function applyEvidenceHash() {
  const match = /^#(frame|evidence)-(\d+)$/.exec(location.hash);
  if (!match) {
    if (!state.evidenceFilter) return;
    state.evidenceFilter = null;
    $("evidence-filter").hidden = true;
    state.searchOffset = 0;
    await refreshSearch();
    return;
  }
  const [, kind, id] = match;
  state.evidenceFilter = { [kind + "_id"]: id };
  state.searchOffset = 0;
  write("evidence-filter-label", "Showing " + kind + " ID " + id);
  $("evidence-filter").hidden = false;
  await refreshSearch();
  $("observations").scrollIntoView({ block: "start" });
}

function changePage(direction) {
  state.searchOffset = Math.max(0, state.searchOffset + direction * pageSize);
  return refreshSearch();
}

function appendTurn(author, text, evidence, claims) {
  const item = node("article", null, "turn");
  item.append(node("strong", author), node("p", text));
  if (evidence?.length) item.append(refs(evidence));
  if (claims?.length) {
    const detail = node("details");
    detail.append(node("summary", "Evidence contract results"));
    claims.forEach((claim) => {
      const row = node("div", null, "claim");
      row.append(statusTag(claim.status), node("p", claim.reason, "meta"));
      if (claim.evidence_ids?.length) row.append(refs(claim.evidence_ids));
      detail.append(row);
    });
    item.append(detail);
  }
  $("conversation").append(item);
  $("conversation").scrollTop = $("conversation").scrollHeight;
}

async function ask() {
  const question = $("question").value.trim();
  if (state.asked || !question) return;
  state.asked = true;
  $("ask").disabled = true;
  $("ask-mission").disabled = true;
  $("reset-context").disabled = true;
  notice("ask-error");
  try {
    const response = await api("ask", {
      method: "POST",
      body: {
        question,
        ...($("ask-mission").value ? { mission_id: $("ask-mission").value } : {}),
        ...(state.context != null ? { context: state.context } : {}),
      },
    });
    appendTurn("Operator", question);
    appendTurn("Analyst", response.answer, response.evidence_ids, response.claims);
    state.context = response.context ?? null;
    $("analyst-mode").hidden = !response.mode;
    write("analyst-mode", title(response.mode));
    if ($("question").value.trim() === question) $("question").value = "";
  } catch (error) {
    notice("ask-error", error.message);
  } finally {
    state.asked = false;
    $("ask").disabled = false;
    $("ask-mission").disabled = false;
    $("reset-context").disabled = !$("conversation").childElementCount;
  }
}

function resetContext() {
  $("conversation").replaceChildren();
  $("reset-context").disabled = true;
  $("analyst-mode").hidden = true;
  state.context = null;
  notice("ask-error");
}

async function summarize() {
  const missionId = $("summary-mission").value;
  if (!missionId) return;
  const panel = $("summary");
  $("summarize").disabled = true;
  empty(panel, "Loading patrol summary…");
  try {
    const summary = await api("summary", { query: { mission_id: missionId } });
    const counts = [
      ["Indexed frames", summary.frame_count],
      ["Analyzed frames", summary.analyzed_count],
      ["Event episodes", summary.event_count],
      ["Alerts", summary.alert_count],
    ];
    const analysis = summary.analysis_counts || {};
    for (const [status, label] of [
      ["SKIPPED", "Unscheduled frames"],
      ["SKIPPED_QUALITY", "Skipped for image quality"],
      ["FAILED", "Analysis failures"],
    ]) {
      if (analysis[status]) counts.push([label, analysis[status]]);
    }
    const rows = counts.map(([label, count]) => [label, count ?? "—"]);
    const sources = Object.entries(summary.source_counts || {}).map(([source, count]) => title(source) + " (" + count + ")");
    const incidents = (summary.alerts || []).map((alert) => title(alert.rule_id) + " · " + (alert.reason || title(alert.status)));
    const episodes = new Map();
    (summary.events || []).forEach((event) => {
      const key = title(event.category) + " · " + title(event.zone);
      episodes.set(key, (episodes.get(key) || 0) + 1);
    });
    const episodeCounts = [...episodes].map(([key, count]) => key + " (" + count + ")");
    const episodeHeading = summary.events?.length < summary.event_count ? "Recent episodes" : "Episodes";
    const samples = summary.video_samples || [];
    panel.replaceChildren(
      node("p", summary.mission_id, "meta"),
      table(["Metric", "Count"], rows),
      ...(sources.length ? [node("p", "Sources · " + sources.join(", "), "meta")] : []),
      ...(episodeCounts.length ? [node("p", episodeHeading + " · " + episodeCounts.join(", "), "meta")] : []),
      ...incidents.map((item) => node("p", item)),
      ...(summary.evidence_ids?.length ? [refs(summary.evidence_ids)] : []),
      ...(samples.length ? [
        node("h3", "Sampled visual descriptions"),
        ...samples.map((sample) => {
          const item = node("div");
          item.append(
            node("p", (sample.offset_ms / 1000) + " s · " + title(sample.inference_mode), "meta"),
            node("p", sample.caption),
            refs([sample.frame_id], "frame"),
          );
          return item;
        }),
      ] : []),
    );
  } catch (error) {
    panel.replaceChildren(node("p", error.message, "notice error"));
  } finally {
    $("summarize").disabled = !$("summary-mission").value;
  }
}

function percentage(value) {
  return Number.isFinite(value) ? (value * 100).toFixed(1) + "%" : "—";
}

function rounded(value) {
  return Number.isFinite(value) ? Number(value.toPrecision(5)) : "—";
}

function benchmarkSection(name, headers, rows) {
  const section = node("div", null, "benchmark-section");
  section.append(node("h3", name), table(headers, rows));
  return section;
}

const benchmarkNames = {
  latest_observation: "Latest observation",
  quality_blind: "Temporal, quality-blind",
  evidence_contracts: "Observation-aware + contracts",
};

function benchmarkName(key) {
  return Object.hasOwn(benchmarkNames, key) ? benchmarkNames[key] : title(key);
}

function comparisonTable(comparisons) {
  const rows = Object.entries(comparisons).map(([key, metrics]) => [
    benchmarkName(key),
    metrics.unsupported_claims == null ? "—" : metrics.unsupported_claims + " / " + metrics.unsupported_opportunities,
    percentage(metrics.supported_claim_recall),
    percentage(metrics.exact_state_accuracy),
    rounded(metrics.event_count_mae),
    metrics.alert_metrics_applicable === false ? "N/A" : percentage(metrics.alert_precision),
    metrics.alert_metrics_applicable === false ? "N/A" : percentage(metrics.alert_recall),
  ]);
  return benchmarkSection("Synthetic case comparison", [
    "Method", "Unsupported claims", "Supported claim recall",
    "State accuracy", "Episode count MAE", "Alert precision", "Alert recall",
  ], rows);
}

function claimOutcomeTable(comparisons) {
  const statuses = ["SUPPORTED", "INSUFFICIENT", "CONTRADICTED"];
  const rows = Object.entries(comparisons).map(([key, metrics]) => [
    benchmarkName(key),
    metrics.cases,
    ...statuses.map((status) => {
      const outcome = metrics.claim_outcomes?.[status];
      return outcome == null ? "—" : outcome.count + " (" + percentage(outcome.rate) + ")";
    }),
    percentage(metrics.non_supported_rate),
  ]);
  return benchmarkSection("Synthetic claim outcomes", [
    "Method", "Test cases", "Supported", "Insufficient", "Contradicted", "Combined non-supported rate",
  ], rows);
}

function scalabilityTable(trials) {
  const rows = trials.map((sample) => [
    sample.rows, sample.trials, rounded(sample.insert_median_ms), rounded(sample.insert_p95_ms), sample.db_bytes,
  ]);
  return benchmarkSection("Synthetic index scaling", ["Rows", "Trials", "Median insert (ms)", "P95 insert (ms)", "Database (bytes)"], rows);
}

async function loadBenchmark() {
  const panel = $("benchmarks");
  try {
    const result = await api("benchmarks");
    const ready = result.status !== "NOT RUN";
    write("benchmark-status", result.status ? title(result.status) : "");
    if (!ready) return empty(panel, "No benchmark artifact is available.");
    const tables = [];
    if (result.comparisons) {
      tables.push(comparisonTable(result.comparisons));
      if (Object.values(result.comparisons).some((metrics) => metrics.claim_outcomes)) {
        tables.push(claimOutcomeTable(result.comparisons));
      }
    }
    if (result.scalability?.length) tables.push(scalabilityTable(result.scalability));
    if (result.real_vlm?.status) {
      const vision = node("div", null, "benchmark-section");
      vision.append(node("h3", "Real VLM evaluation"), node("p", title(result.real_vlm.status), "meta"));
      tables.push(vision);
    }
    const raw = node("details", null, "raw-data");
    raw.append(node("summary", "Raw benchmark artifact"), node("pre", JSON.stringify(result, null, 2)));
    panel.replaceChildren(...tables, raw);
  } catch (error) {
    write("benchmark-status", "Unavailable");
    empty(panel, error.message);
  }
}

async function refreshPatrol() {
  const missionId = state.replay?.mission_id;
  const query = { mission_id: missionId, limit: logLimit };
  const loadLog = async (path, render, countId) => {
    try {
      const result = await api(path, { query });
      if (missionId === state.replay?.mission_id) render(result);
    } catch (error) {
      if (missionId === state.replay?.mission_id) {
        write(countId, "");
        empty($(path), error.message);
      }
    }
  };
  const panels = await Promise.allSettled([
    loadLog("events", renderEvents, "event-count"),
    loadLog("alerts", renderAlerts, "alert-count"),
    refreshZones(),
    loadTimeline(),
    loadMissions(),
    refreshSearch(),
  ]);
  for (const panel of panels) {
    if (panel.status === "rejected") notice("replay-error", panel.reason.message);
  }
}

async function changeReplay(action, body) {
  state.replayBusy = true;
  updateReplayControls();
  try {
    applyReplay(await api("replay/" + action, { method: "POST", body }));
    await refreshPatrol();
  } catch (error) {
    notice("replay-error", error.message);
  } finally {
    state.replayBusy = false;
    updateReplayControls();
  }
}

async function poll() {
  try {
    if (!state.replayBusy) {
      const initial = state.replay;
      const replay = await api("replay/status");
      if (!state.replayBusy && initial === state.replay && applyReplay(replay)) await refreshPatrol();
    }
  } catch (error) {
    notice("replay-error", error.message);
  } finally {
    setTimeout(poll, 1000);
  }
}

$("fixture").addEventListener("change", updateReplayControls);
$("replay-form").addEventListener("submit", (event) => {
  event.preventDefault();
  changeReplay("start", { fixture_id: $("fixture").value, speed: Number($("speed").value) });
});
$("stop").addEventListener("click", () => changeReplay("stop"));
$("video").addEventListener("loadedmetadata", seekVideo);
$("video").addEventListener("play", () => {
  state.following = false;
  $("follow").disabled = !state.replay?.latest_frame;
});
$("video").addEventListener("timeupdate", syncVideoFrame);
$("video").addEventListener("error", () => {
  if (!$("video").hidden) notice("video-error", "The browser could not play this video.");
});
$("timeline").addEventListener("input", () => {
  const frame = state.timeline[$("timeline").value];
  if (!frame) return;
  state.following = false;
  renderFrame(frame, true);
  updateTimelineControl();
});
$("follow").addEventListener("click", () => {
  state.following = true;
  renderFrame(state.replay.latest_frame, true);
  updateTimelineControl();
});
$("search-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const formData = new FormData(event.currentTarget);
  state.searchFilters = Object.fromEntries([...formData].map(([key, value]) => [
    key,
    key.endsWith("_utc") ? sourceTime(value) : value.trim(),
  ]));
  state.searchOffset = 0;
  if (state.evidenceFilter) location.hash = "#observations";
  else refreshSearch();
});
$("search-form").addEventListener("reset", () => {
  state.searchFilters = {};
  state.searchOffset = 0;
  if (state.evidenceFilter) location.hash = "#observations";
  else refreshSearch();
});
$("clear-evidence").addEventListener("click", () => { location.hash = "#observations"; });
$("previous-page").addEventListener("click", () => changePage(-1));
$("next-page").addEventListener("click", () => changePage(1));
window.addEventListener("hashchange", applyEvidenceHash);
$("memory-form").addEventListener("submit", (event) => {
  event.preventDefault();
  state.asOf = sourceTime($("as-of").value);
  refreshZones();
});
$("memory-form").addEventListener("reset", () => {
  state.asOf = null;
  refreshZones();
});
$("ask-form").addEventListener("submit", (event) => {
  event.preventDefault();
  ask();
});
$("ask-mission").addEventListener("change", resetContext);
$("reset-context").addEventListener("click", resetContext);
$("summary-mission").addEventListener("change", () => { $("summarize").disabled = !$("summary-mission").value; });
$("summary-form").addEventListener("submit", (event) => {
  event.preventDefault();
  summarize();
});

loadFixtures().catch((error) => notice("replay-error", error.message));
loadBenchmark();
applyEvidenceHash();
poll();

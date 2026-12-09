let api = "";
let apiConfigError = "";
let apiConfigReady = Promise.resolve();
let token = localStorage.getItem("idea-validator-token") || "";
let activeRun = null;
let lastIdea = null;
let lastProfile = null;
let evidenceById = {};

const $ = (id) => document.getElementById(id);
const message = (text, error = false) => {
  const target = $("auth-screen").hidden ? $("message") : $("auth-message");
  target.textContent = text || "";
  target.className = error ? "error" : "";
};
function routePage(page, updateHash = true) {
  if (!token) {
    $("auth-screen").hidden = false;
    $("app-shell").hidden = true;
    if (updateHash && location.hash !== "#/login") location.hash = "/login";
    return;
  }
  const known = ["account", "discover", "validate", "verdict", "agents", "challenge", "history"];
  const selected = known.includes(page) ? page : "account";
  $("auth-screen").hidden = true;
  $("app-shell").hidden = false;
  document.querySelectorAll("[data-page]").forEach(view => { view.hidden = view.dataset.page !== selected; });
  document.querySelectorAll("[data-route]").forEach(link => {
    if (link.dataset.route === selected) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
  if (updateHash && location.hash !== `#/${selected}`) location.hash = `/${selected}`;
}
function authOnly() {
  $("auth-screen").hidden = false;
  $("app-shell").hidden = true;
}
document.querySelectorAll("[data-route]").forEach(link => {
  link.addEventListener("click", event => {
    event.preventDefault();
    routePage(link.dataset.route);
  });
});
window.addEventListener("hashchange", () => {
  const page = location.hash.replace(/^#\/?/, "").trim();
  routePage(page === "login" ? "account" : page, false);
});
const profileFromForm = () => {
  const f = new FormData($("profile"));
  return {
    user_id: "",
    skills: String(f.get("skills") || "").split(",").map(x => x.trim()).filter(Boolean),
    hours_per_week: Number(f.get("hours_per_week")),
    weeks_available: Number(f.get("weeks_available")),
    team_size: Number(f.get("team_size")),
    compute: f.get("compute"),
    goal: f.get("goal"),
    interests: String(f.get("interests") || "").split(",").map(x => x.trim()).filter(Boolean),
  };
};

async function call(path, options = {}) {
  message(`Requesting ${path}…`);
  await apiConfigReady;
  if (apiConfigError) throw new Error(`Could not load API configuration: ${apiConfigError}`);
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(`${api}${path}`, { ...options, headers });
  const text = await response.text();
  let data;
  try { data = text ? JSON.parse(text) : {}; } catch { data = text; }
  if (response.status === 401 && !path.startsWith("/auth/")) {
    token = "";
    localStorage.removeItem("idea-validator-token");
    $("auth-notice").textContent = `API: ${api} · sign in again to continue`;
    authOnly();
    throw new Error("Your session expired. Sign in again, then retry.");
  }
  if (!response.ok) throw new Error(typeof data === "string" ? data : JSON.stringify(data));
  return data;
}

function formObject(form) { return Object.fromEntries(new FormData(form).entries()); }
function setToken(data) {
  token = data.access_token;
  localStorage.setItem("idea-validator-token", token);
  $("notice").textContent = `API: ${api} · session active`;
  routePage("account");
  message("Signed in. Set up or load your account profile to continue.");
}
async function completeSignIn(data) {
  setToken(data);
  try {
    showProfile(await call("/profile"));
    message("Signed in. Your saved profile is loaded.");
  } catch (error) {
    if (/profile not set|HTTP 404|\"status\":404/.test(error.message)) {
      message("Account ready. Complete your profile and choose Save profile.");
      return;
    }
    message(error.message, true);
  }
}
function drawCard(title, data) {
  const element = document.createElement("article");
  element.className = "card";
  const heading = document.createElement("h3");
  heading.textContent = title;
  const pre = document.createElement("pre");
  pre.textContent = JSON.stringify(data, null, 2);
  element.append(heading, pre);
  return element;
}
function drawEvidence(item) {
  const element = document.createElement("article");
  element.className = "card";
  addText(element, "h3", item.name || "Retrieved source");
  addText(element, "p", `Evidence ID: ${item.evidence_id}`);
  const sourceLabels = { github: "GitHub", hn: "Hacker News", producthunt: "Product Hunt", partner_checkpoint: "Partner checkpoint excerpt" };
  addText(element, "p", `Source: ${sourceLabels[item.source] || item.source || "unspecified"}`);
  addText(element, "blockquote", item.quote || "No quote was returned.");
  if (item.url) {
    const link = document.createElement("a");
    link.href = item.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = "Open source";
    element.append(link);
  } else addText(element, "p", "Original source URL is not present in the partner checkpoint.");
  return element;
}
function addText(parent, tag, text) {
  const element = document.createElement(tag);
  element.textContent = text;
  parent.append(element);
  return element;
}
function showProfile(profile) {
  lastProfile = profile;
  const form = $("profile");
  for (const name of ["hours_per_week", "weeks_available", "team_size", "compute", "goal"]) {
    if (profile[name] !== undefined) form.elements[name].value = profile[name];
  }
  form.elements.skills.value = (profile.skills || []).join(", ");
  form.elements.interests.value = (profile.interests || []).join(", ");
}
function evidenceLinks(container, ids) {
  if (!ids?.length) return;
  const line = document.createElement("p");
  line.append("Evidence: ");
  ids.forEach((id, index) => {
    if (index) line.append(", ");
    const item = evidenceById[id];
    if (item?.url) {
      const link = document.createElement("a");
      link.href = item.url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = id;
      line.append(link);
    } else {
      const span = document.createElement("span");
      span.textContent = id;
      line.append(span);
    }
  });
  container.append(line);
}
async function challengeClaim(claim, evidenceId) {
  const evidence = evidenceById[evidenceId];
  if (!evidence?.quote) {
    message(`Cannot challenge this claim yet: evidence text for ${evidenceId} was not included in the response.`, true);
    return;
  }
  try {
    const result = await call(`/ideas/${encodeURIComponent(lastIdea?.id || "current")}/challenge`, {
      method: "POST",
      body: JSON.stringify({ claim, evidence_ids: [evidenceId], quote: evidence.quote }),
    });
    $("challenge-result").replaceChildren(drawCard("Claim check", result));
    routePage("challenge");
    $("challenge-result").scrollIntoView({ behavior: "smooth", block: "center" });
  } catch (error) { message(error.message, true); }
}

function renderVerdict(data) {
  const card = data.verdict_card || data.result || data;
  const isPreliminary = data.status === "failed" && Boolean(data.verdict_card);
  const verdict = typeof card.verdict === "object" ? card.verdict : card;
  evidenceById = Object.fromEntries((card.evidence || data.evidence || []).map(item => [item.evidence_id, item]));
  const host = $("verdict");
  host.replaceChildren();
  $("verdict-empty").hidden = true;
  const panel = document.createElement("article");
  panel.className = "card";
  addText(panel, "h3", `${isPreliminary ? "Preliminary verdict (workflow incomplete)" : "Verdict"}: ${verdict.verdict || data.status || "not returned"}`);
  if (data.status === "failed" || data.error) {
    addText(panel, "p", isPreliminary
      ? `A later workflow step failed (${data.error || "no error detail"}); this preliminary result does not include completed claim challenges.`
      : `Workflow error: ${data.error || "No error detail returned by the service."}`);
  }
  const scoreUnavailable = verdict.gates?.scoring === "unknown";
  if (verdict.score !== undefined) addText(panel, "p", `Weighted score: ${scoreUnavailable ? "Not computed" : verdict.score}`);
  if (verdict.confidence !== undefined) addText(panel, "p", `Confidence: ${scoreUnavailable ? "Not computed" : verdict.confidence}`);
  if (verdict.stability) addText(panel, "p", `Stability: ${verdict.stability}`);
  if (card.cost_usd !== undefined) addText(panel, "p", `Run spend: $${card.cost_usd}`);

  if (verdict.gates) {
    addText(panel, "h4", "Hard gates");
    for (const [name, result] of Object.entries(verdict.gates)) {
      addText(panel, "p", `${name}: ${result}`);
      if (verdict.gate_details?.[name]) addText(panel, "p", verdict.gate_details[name]);
    }
  }
  const weights = verdict.weights;
  if (weights) panel.append(drawCard("Weights", weights));

  const scores = card.scores || verdict.scores || [];
  for (const fallback of (card.scoring_fallbacks || [])) {
    addText(panel, "p", `Hosted scorer fallback used for ${fallback.dimension}: ${fallback.model} (local scorer: ${fallback.reason}).`);
  }
  if (scores.length) {
    addText(panel, "h4", "Six dimensions");
    for (const score of scores) {
      const row = document.createElement("article");
      row.className = "card";
      if (score.abstained) {
        addText(row, "h4", `${score.dimension}: not scored`);
        addText(row, "p", score.reason || "The scorer abstained for this dimension.");
        panel.append(row);
        continue;
      }
      addText(row, "h4", `${score.dimension}: ${score.score}/5`);
      if (score.model) addText(row, "p", `Scored by: ${score.model}`);
      if (score.confidence !== undefined) addText(row, "p", `Confidence: ${score.confidence}`);
      if (score.reason) addText(row, "p", score.reason);
      evidenceLinks(row, score.evidence_ids);
      const citedId = score.evidence_ids?.[0];
      if (citedId) {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = "Challenge this claim";
        button.onclick = () => challengeClaim(score.reason || `${score.dimension} score`, citedId);
        row.append(button);
      }
      panel.append(row);
    }
  }
  if (verdict.thresholds) panel.append(drawCard("Thresholds", verdict.thresholds));
  if (verdict.sensitivity) panel.append(drawCard("Sensitivity", verdict.sensitivity));
  if (verdict.what_would_make_go?.length) {
    addText(panel, "h4", "What would make this GO?");
    for (const item of verdict.what_would_make_go) {
      const row = document.createElement("article");
      row.className = "card";
      addText(row, "p", `${item.change} (score ${item.new_score}; ${item.new_verdict})`);
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = "Use this suggestion";
      button.onclick = () => {
        if (!lastIdea) return message("Submit an idea before applying a change.", true);
        $("validate").elements.summary.value = item.change;
        $("whatif-suggestions").dataset.change = item.change;
        message("Review the new summary above, then apply it as version 2.");
        let apply = $("apply-version-2");
        if (!apply) {
          apply = document.createElement("button");
          apply.id = "apply-version-2";
          apply.type = "button";
          apply.textContent = "Apply reviewed change as version 2";
          apply.onclick = applyVersion2;
          $("whatif-suggestions").append(apply);
        }
      };
      row.append(button);
      panel.append(row);
    }
  }
  host.append(panel);

  if (verdict.verdict === "INSUFFICIENT_EVIDENCE") {
    $("insufficient").hidden = false;
    const missing = verdict.missing || data.missing || data.error;
    const evidenceGate = verdict.gates?.evidence;
    $("missing").textContent = missing || (evidenceGate ? `Evidence gate: ${evidenceGate}. The engine did not return a more specific missing-evidence list.` : "The verdict did not include a list of missing evidence.");
  } else $("insufficient").hidden = true;

  const clarification = $("clarification");
  clarification.replaceChildren();
  if (data.status === "awaiting_clarification" || data.question) {
    addText(clarification, "p", data.question || "Please clarify the highlighted item.");
    const answer = document.createElement("input");
    answer.id = "clarification-answer";
    answer.placeholder = "Your answer";
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = "Submit answer";
    button.onclick = async () => {
      try { await call(`/runs/${encodeURIComponent(data.run_id)}/answer`, { method: "POST", body: JSON.stringify({ answer: answer.value }) }); }
      catch (error) { message(error.message, true); }
    };
    clarification.append(answer, button);
  }
  renderApproval(data);
}

function renderApproval(data) {
  const host = $("approval");
  host.replaceChildren();
  if (data.status !== "awaiting_approval") return;
  addText(host, "p", data.question || "Approval is required before continuing.");
  const amount = data.estimated_cost ?? data.cost_usd;
  if (amount !== undefined) addText(host, "p", `Stated cost: $${amount}`);
  else addText(host, "p", "The service did not provide a cost estimate.");
  for (const decision of ["approved", "declined"]) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = decision === "approved" ? "Approve" : "Decline";
    button.onclick = async () => {
      try { await call(`/runs/${encodeURIComponent(data.run_id)}/approve`, { method: "POST", body: JSON.stringify({ decision }) }); }
      catch (error) { message(error.message, true); }
    };
    host.append(button);
  }
}

function showLiveEvent(record) {
  const isModelCall = record.kind === "llm_call";
  const tokensUnreported = isModelCall && !record.tokens_in && !record.tokens_out;
  const costUnreported = isModelCall && !record.cost_usd;
  const details = {
    agent: record.agent,
    tool: record.tool,
    kind: record.kind,
    model: record.model || "not recorded",
    latency_ms: record.latency_ms,
    cost_usd: costUnreported ? "not reported" : record.cost_usd,
    tokens_in: tokensUnreported ? "not reported" : record.tokens_in,
    tokens_out: tokensUnreported ? "not reported" : record.tokens_out,
    cache_hit: record.cache_hit,
    error: record.error,
  };
  $("live").prepend(drawCard(`${record.agent || "Agent"}${record.tool ? ` → ${record.tool}` : ""}`, details));
}

async function followRun(runId) {
  activeRun = runId;
  $("agent-status").textContent = `Run ${runId}: connected to progress stream`;
  try {
    const response = await fetch(`${api}/runs/${encodeURIComponent(runId)}/events`, { headers: { Authorization: `Bearer ${token}` } });
    if (!response.ok || !response.body) throw new Error(`SSE returned HTTP ${response.status}`);
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let split;
      while ((split = buffer.indexOf("\n\n")) >= 0) {
        const frame = buffer.slice(0, split);
        buffer = buffer.slice(split + 2);
        const type = frame.split("\n").find(line => line.startsWith("event:"))?.slice(6).trim() || "message";
        const text = frame.split("\n").filter(line => line.startsWith("data:")).map(line => line.slice(5).trim()).join("\n");
        if (!text) continue;
        try {
          const payload = JSON.parse(text);
          if (type === "status") {
            $("agent-status").textContent = `Run ${runId}: ${payload.status}`;
            renderVerdict(payload);
            return;
          }
          showLiveEvent(payload);
        } catch { /* ignore keep-alive/comment frames */ }
      }
    }
  } catch (error) {
    try {
      const status = await call(`/runs/${encodeURIComponent(runId)}`);
      $("agent-status").textContent = `Run ${runId}: ${status.status || error.message}`;
      renderApproval(status);
    } catch (fallback) { $("agent-status").textContent = `Run ${runId}: ${fallback.message}`; }
  }
}

async function applyVersion2() {
  try {
    const summary = $("validate").elements.summary.value.trim();
    if (!activeRun) throw new Error("No completed run is available for version 2.");
    lastIdea.summary = summary;
    lastIdea.text = [summary, lastIdea.problem].filter(Boolean).join("\n");
    const result = await call(`/ideas/${encodeURIComponent(lastIdea.id)}/whatif`, {
      method: "POST",
      body: JSON.stringify({ change: summary, idea: lastIdea, profile: lastProfile, previous_run_id: activeRun, changed_fields: ["idea"] }),
    });
    $("whatif-suggestions").replaceChildren();
    renderVerdict(result);
    activeRun = result.run_id;
    followRun(result.run_id);
  } catch (error) { message(error.message, true); }
}

for (const id of ["register", "login"]) {
  $(id).addEventListener("submit", async event => {
    event.preventDefault();
    try { await completeSignIn(await call(`/auth/${id}`, { method: "POST", body: JSON.stringify(formObject(event.target)) })); }
    catch (error) { message(error.message, true); }
  });
}
$("logout").onclick = () => {
  token = "";
  localStorage.removeItem("idea-validator-token");
  location.hash = "/login";
  authOnly();
  message("You are signed out.");
};
$("load-profile").onclick = async () => {
  try { showProfile(await call("/profile")); message("Profile loaded."); }
  catch (error) { message(error.message, true); }
};
$("profile").addEventListener("submit", async event => {
  event.preventDefault();
  try { showProfile(await call("/profile", { method: "PUT", body: JSON.stringify(profileFromForm()) })); message("Profile saved."); }
  catch (error) { message(error.message, true); }
});
$("discover").addEventListener("submit", async event => {
  event.preventDefault();
  try {
    const wish = new FormData(event.target).get("niche_wish");
    const profile = lastProfile || await call("/profile");
    const result = await call("/discover", { method: "POST", body: JSON.stringify({ profile, niche_wish: wish, run_id: null }) });
    activeRun = result.run_id;
    const validationById = new Map((result.validations || []).map(item => [item.idea?.id, item.validation]));
    const rows = (result.survivors || []).map(idea => {
      const validation = validationById.get(`idea_${idea.name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "")}`) || (result.validations || []).find(item => item.idea?.name === idea.name)?.validation;
      const verdictCard = validation?.verdict_card || {};
      const verdict = verdictCard.verdict || {};
      const reason = verdict.reason || idea.summary || "No short reason was returned.";
      return drawCard(`${idea.name} · ${verdict.verdict || validation?.status || "not validated"}`, { reason, score: verdict.score, idea, validation });
    });
    $("discover-results").replaceChildren(...rows);
    const evidence = result.retrieved_evidence || [];
    $("retrieved-results").replaceChildren(...evidence.map(drawEvidence));
    $("retrieved-panel").hidden = evidence.length === 0;
    $("retrieved-limits").hidden = !evidence.some(item => item.source === "partner_checkpoint");
    if (result.status === "failed") {
      const detail = result.error || "The Discover workflow failed without an error detail.";
      if (evidence.length) {
        $("discover-results").replaceChildren(drawCard("Evidence retrieved; idea generation did not finish", {
          detail: `The knowledge base returned ${evidence.length} source excerpts, but a later Discover step failed (${detail}). The evidence below is still available to inspect.`,
        }));
        message(`Retrieved ${evidence.length} evidence excerpts; idea generation stopped: ${detail}.`, true);
      } else {
        $("discover-results").replaceChildren(drawCard("Discover failed", { status: result.status, detail }));
        message(`Discover failed: ${detail}`, true);
      }
    } else if (result.status === "awaiting_approval") {
      message(result.question || "Discover is waiting for approval.");
    } else if (rows.length === 0) {
      if (evidence.length) {
        $("discover-results").replaceChildren(drawCard("No new ideas proposed", {
          status: result.status,
          detail: "The workflow retrieved the evidence shown below, but the ideation step did not return a supported new idea.",
          retrieved_evidence_count: evidence.length,
        }));
        message(`Retrieved ${evidence.length} evidence excerpt${evidence.length === 1 ? "" : "s"}; no new idea passed the workflow.`);
      } else {
        const detail = "The workflow found no evidence matching this niche in the current index. Try wording closer to the indexed card names or descriptions.";
        $("discover-results").replaceChildren(drawCard("No matching evidence", { status: result.status, detail }));
        message("Discover found no matching evidence in the Knowledge Base.", true);
      }
    } else {
      message(`Discover completed: ${rows.length} idea${rows.length === 1 ? "" : "s"} returned; ${evidence.length} evidence excerpts retrieved.`);
    }
    renderApproval(result);
    followRun(result.run_id);
  } catch (error) { message(error.message, true); }
});
$("validate").addEventListener("submit", async event => {
  event.preventDefault();
  try {
    const fields = formObject(event.target);
    lastIdea = { id: `idea-${Date.now()}`, name: fields.name, summary: fields.summary, problem: fields.problem, customer: fields.customer, niche_tags: String(fields.niche_tags || "").split(",").map(x => x.trim()).filter(Boolean), stage: "unknown", text: [fields.summary, fields.problem].filter(Boolean).join("\n") };
    lastProfile = lastProfile || await call("/profile");
    const result = await call("/validate", { method: "POST", body: JSON.stringify({ idea: lastIdea, profile: lastProfile }) });
    activeRun = result.run_id;
    renderVerdict(result);
    if (result.status === "failed") {
      message(result.verdict_card
        ? "Validation returned a preliminary verdict, but a later workflow step failed. See the verdict details."
        : `Validation failed before a verdict was returned (${result.error || "unknown error"}).`, true);
    } else {
      message("Validation completed. See the verdict details.");
    }
    routePage("verdict");
    followRun(result.run_id);
  } catch (error) { message(error.message, true); }
});
$("challenge").onclick = async () => {
  try {
    const result = await call(`/ideas/${encodeURIComponent(lastIdea?.id || "current")}/challenge`, { method: "POST", body: JSON.stringify({ claim: $("claim").value, evidence_ids: [$("evidence-id").value], quote: $("quote").value }) });
    $("challenge-result").replaceChildren(drawCard("Claim check", result));
  } catch (error) { message(error.message, true); }
};
$("history").onclick = async () => {
  try {
    const items = await call("/ideas");
    $("history-results").replaceChildren(...items.map(item => drawCard(`Run ${item.run_id}`, item)));
  } catch (error) { message(error.message, true); }
};
$("compare").onclick = async () => {
  try {
    const result = await call(`/compare?left=${encodeURIComponent($("compare-a").value)}&right=${encodeURIComponent($("compare-b").value)}`);
    const host = $("compare-result");
    host.replaceChildren();
    const scores = result.scores || result.dimensions;
    if (scores) {
      const table = document.createElement("table");
      table.innerHTML = "<thead><tr><th>Dimension</th><th>Idea A</th><th>Idea B</th></tr></thead>";
      const body = document.createElement("tbody");
      for (const dimension of ["demand_pain", "competition", "differentiation", "feasibility", "risk", "learning"]) {
        const row = document.createElement("tr");
        for (const value of [dimension, scores.left?.[dimension], scores.right?.[dimension]]) addText(row, "td", String(value ?? "—"));
        body.append(row);
      }
      table.append(body); host.append(table);
    } else host.append(drawCard("Comparison", result));
  } catch (error) { message(error.message, true); }
};

apiConfigReady = fetch("/runtime-config.json").then(response => {
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}).then(config => {
  api = config.apiBaseUrl || "";
  const endpoint = api || "same origin";
  $("auth-notice").textContent = `Connected to ${endpoint}. Sign in or create an account to continue.`;
  $("notice").textContent = `API: ${endpoint}`;
}).catch(error => {
  apiConfigError = error.message;
  $("auth-notice").textContent = `Runtime API configuration unavailable: ${error.message}`;
});

apiConfigReady.then(async () => {
  if (apiConfigError) return authOnly();
  if (!token) {
    authOnly();
    return;
  }
  try {
    const response = await fetch(`${api}/profile`, { headers: { Authorization: `Bearer ${token}` } });
    if (response.status === 401) throw new Error("Your saved session expired. Please sign in again.");
    if (!response.ok && response.status !== 404) throw new Error(`Could not verify the saved session (HTTP ${response.status}).`);
    if (response.ok) showProfile(await response.json());
    $("notice").textContent = `API: ${api || "same origin"} · session active`;
    const page = location.hash.replace(/^#\/?/, "").trim();
    routePage(page === "login" ? "account" : page, false);
  } catch (error) {
    token = "";
    localStorage.removeItem("idea-validator-token");
    authOnly();
    message(error.message, true);
  }
});

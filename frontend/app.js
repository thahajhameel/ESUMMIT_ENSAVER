/* Ensaver Frontend Application — Pure Vanilla JS + Custom Interactive SVG Charts */

const state = {
  overview: null,
  currentSiteId: "cold_storage",
  useCustomCsv: false,
  appliedFixes: [],
  stressPct: 0,
  siteData: null,
  computeData: null,
  regionMatrix: [],
};

const fmtRs = (n) => `Rs ${Math.round(Number(n) || 0).toLocaleString("en-IN")}`;
const fmtNum = (n) => Math.round(Number(n) || 0).toLocaleString("en-IN");

async function apiGet(url) {
  const res = await fetch(url);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "Request failed");
  return data;
}

async function apiPost(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "Request failed");
  return data;
}

/* ==================== TAB NAVIGATION ==================== */
function switchTab(tabName) {
  document.querySelectorAll(".nav-tab").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabName);
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `tab-${tabName}`);
  });
}

document.querySelectorAll(".nav-tab").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

document.querySelectorAll("[data-jump]").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.jump));
});

/* ==================== OVERVIEW RENDER ==================== */
function renderOverview() {
  const ov = state.overview;
  if (!ov) return;

  const site = state.siteData || ov.default_site;
  const comp = state.computeData || ov.compute;

  const siteSave = site.summary.potential_monthly_savings_inr;
  const compSave = comp.monthly_projected_savings_inr;
  const totalSave = siteSave + compSave;

  const siteCo2 = site.summary.potential_co2_kg_month;
  const compCo2 = comp.monthly_projected_co2_kg;
  const totalCo2 = siteCo2 + compCo2;
  const trees = Math.round((totalCo2 * 12) / 21.7);

  document.getElementById("ov-total-savings").textContent = fmtRs(totalSave);
  document.getElementById("ov-savings-breakdown").textContent =
    `Sites ${fmtRs(siteSave)} + Compute ${fmtRs(compSave)}`;
  document.getElementById("ov-total-co2").textContent = `${fmtNum(totalCo2)} kg`;
  document.getElementById("ov-trees-equiv").textContent = `~${fmtNum(trees)} trees planted/yr equivalent`;

  document.getElementById("ov-site-score").textContent = `Score: ${site.site.fitness_score}/100`;
  document.getElementById("ov-site-name").textContent = site.site.name;
  document.getElementById("ov-site-save").textContent = `${fmtRs(siteSave)}/mo`;
  const topDiag = site.diagnostics[0];
  document.getElementById("ov-site-quote").textContent = topDiag
    ? `"${topDiag.plain_english}"`
    : "Facility operating right on baseline!";

  document.getElementById("ov-compute-pct").textContent = `${comp.batch_co2_saved_pct}% CO₂ Cut`;
  document.getElementById("ov-compute-jobs").textContent = `${comp.job_count} Active Workloads`;
  document.getElementById("ov-compute-save").textContent = `${fmtRs(compSave)}/mo`;
  const topJob = comp.jobs[0];
  document.getElementById("ov-compute-quote").textContent = topJob
    ? topJob.plain_english
    : "No jobs queued yet.";

  // 4-step flywheel
  const fwGrid = document.getElementById("flywheel-grid");
  fwGrid.innerHTML = ov.business.flywheel
    .map(
      (s) => `
      <div class="flywheel-step">
        <span class="step-num">${s.step}</span>
        <h4>${s.name}</h4>
        <div class="step-line"><span class="step-tag accent-green">Sites:</span> ${s.sites_desc}</div>
        <div class="step-line"><span class="step-tag accent-blue">Compute:</span> ${s.compute_desc}</div>
      </div>`
    )
    .join("");
}

/* ==================== ENSAVER SITES ==================== */
async function refreshSiteAnalysis() {
  const data = await apiPost("/api/sites/analyze", {
    site_id: state.currentSiteId,
    applied_fixes: state.appliedFixes,
    compressor_stress_pct: state.stressPct,
    use_custom_csv: state.useCustomCsv,
  });
  state.siteData = data;
  renderSiteView();
  renderOverview();
  refreshBusinessSimulation();
}

function renderSiteView() {
  const data = state.siteData;
  if (!data) return;

  const { site, summary, diagnostics, hourly_series } = data;

  // Fitness Ring
  const score = site.fitness_score;
  const ring = document.getElementById("site-fitness-ring");
  const circumference = 2 * Math.PI * 50;
  ring.style.strokeDasharray = circumference.toFixed(1);
  ring.style.strokeDashoffset = (circumference * (1 - score / 100)).toFixed(1);
  ring.style.stroke = score >= 85 ? "#059669" : score >= 68 ? "#d97706" : "#dc2626";

  document.getElementById("site-fitness-num").textContent = score;
  document.getElementById("site-name-heading").textContent = site.name;
  document.getElementById("site-type-meta").textContent = `${site.type} · ${fmtNum(site.area_sqft)} sq.ft`;

  const gradeEl = document.getElementById("site-fitness-grade");
  gradeEl.textContent = site.fitness_grade;
  gradeEl.className = "grade-badge " + (score >= 85 ? "good" : score < 68 ? "bad" : "");

  // KPIs
  document.getElementById("site-current-bill").textContent = `${fmtRs(summary.current_monthly_bill_inr)}/mo`;
  document.getElementById("site-clean-baseline").textContent = `Healthy target: ${fmtRs(summary.clean_baseline_bill_inr)}/mo`;
  document.getElementById("site-potential-save").textContent = `${fmtRs(summary.potential_monthly_savings_inr)}/mo`;
  document.getElementById("site-realized-save").textContent =
    summary.realized_monthly_savings_inr > 0
      ? `Simulated fixes saving: ${fmtRs(summary.realized_monthly_savings_inr)}/mo`
      : "Toggle fixes below to simulate savings";

  const activeCo2 = summary.realized_co2_kg_month > 0 ? summary.realized_co2_kg_month : summary.potential_co2_kg_month;
  document.getElementById("site-co2-save").textContent = `${fmtNum(activeCo2)} kg/mo`;
  document.getElementById("site-waste-pct").textContent = `${summary.waste_pct_of_bill}% of bill is avoidable waste`;

  // Diagnostics Cards
  const listEl = document.getElementById("diagnostics-list");
  if (!diagnostics.length) {
    listEl.innerHTML = `<div class="diag-card applied"><div class="diag-plain">No major waste detected — this facility is operating within healthy baseline limits!</div></div>`;
  } else {
    listEl.innerHTML = diagnostics
      .map(
        (d) => `
      <div class="diag-card sev-${d.severity} ${d.applied ? "applied" : ""}">
        <div class="diag-top">
          <span class="diag-cat">${d.category}</span>
          <span class="diag-save-pill">+${fmtRs(d.monthly_savings_inr)}/mo</span>
        </div>
        <div class="diag-plain">"${d.plain_english}"</div>
        <div class="diag-footer">
          <span>Action: ${d.action} · ${fmtNum(d.monthly_co2_kg_saved)} kg CO₂/mo</span>
          <button class="btn small-btn ${d.applied ? "btn-primary" : "btn-outline"}" data-fix-id="${d.id}">
            ${d.applied ? "Fix Applied ✓" : "Simulate Fix"}
          </button>
        </div>
      </div>`
      )
      .join("");

    listEl.querySelectorAll("[data-fix-id]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.fixId;
        if (state.appliedFixes.includes(id)) {
          state.appliedFixes = state.appliedFixes.filter((x) => x !== id);
        } else {
          state.appliedFixes.push(id);
        }
        refreshSiteAnalysis();
      });
    });
  }

  renderSitesChart(hourly_series);
}

function renderSitesChart(series) {
  const svg = document.getElementById("sites-chart");
  const W = 760;
  const H = 280;
  const pad = { top: 20, right: 20, bottom: 34, left: 48 };
  const plotW = W - pad.left - pad.right;
  const plotH = H - pad.top - pad.bottom;

  const maxKw = Math.max(...series.map((d) => Math.max(d.actual_kw, d.expected_kw, d.unfixed_kw)), 50) * 1.12;
  const xAt = (i) => pad.left + (i / 23) * plotW;
  const yAt = (kw) => pad.top + plotH - (kw / maxKw) * plotH;

  // Peak tariff band (18:00 to 21:00 -> indices 18..21)
  const peakX1 = xAt(18);
  const peakX2 = xAt(21);

  const actualPts = series.map((d, i) => `${xAt(i).toFixed(1)},${yAt(d.actual_kw).toFixed(1)}`).join(" ");
  const expPts = series.map((d, i) => `${xAt(i).toFixed(1)},${yAt(d.expected_kw).toFixed(1)}`).join(" ");

  // Shaded waste polygon between actual and expected
  const wasteTop = series.map((d, i) => `${xAt(i).toFixed(1)},${yAt(Math.max(d.actual_kw, d.expected_kw)).toFixed(1)}`);
  const wasteBottom = [...series]
    .reverse()
    .map((d, idx) => {
      const i = series.length - 1 - idx;
      return `${xAt(i).toFixed(1)},${yAt(d.expected_kw).toFixed(1)}`;
    });
  const wastePoly = [...wasteTop, ...wasteBottom].join(" ");

  let gridLines = "";
  for (let g = 0; g <= 4; g++) {
    const val = (maxKw * g) / 4;
    const y = yAt(val);
    gridLines += `
      <line x1="${pad.left}" y1="${y}" x2="${W - pad.right}" y2="${y}" stroke="#e2e8f0" stroke-dasharray="3,3"/>
      <text x="${pad.left - 8}" y="${y + 4}" text-anchor="end" font-size="11" fill="#64748b">${Math.round(val)}</text>
    `;
  }

  let xLabels = "";
  for (let h = 0; h < 24; h += 3) {
    xLabels += `<text x="${xAt(h)}" y="${H - 10}" text-anchor="middle" font-size="11" fill="#64748b">${String(h).padStart(2, "0")}:00</text>`;
  }

  const hoverCircles = series
    .map(
      (d, i) => `
      <circle cx="${xAt(i)}" cy="${yAt(d.actual_kw)}" r="5" fill="#dc2626" opacity="0.85" class="chart-pt" data-idx="${i}" style="cursor:pointer"/>
    `
    )
    .join("");

  svg.innerHTML = `
    <rect x="${peakX1}" y="${pad.top}" width="${peakX2 - peakX1}" height="${plotH}" fill="#fef3c7" opacity="0.65"/>
    <text x="${(peakX1 + peakX2) / 2}" y="${pad.top + 14}" text-anchor="middle" font-size="10" font-weight="700" fill="#b45309">PEAK TARIFF</text>
    ${gridLines}
    ${xLabels}
    <text x="14" y="${pad.top + plotH / 2}" transform="rotate(-90 14 ${pad.top + plotH / 2})" text-anchor="middle" font-size="11" fill="#64748b">Power (kW)</text>
    <polygon points="${wastePoly}" fill="#fca5a5" opacity="0.32"/>
    <polyline points="${expPts}" fill="none" stroke="#059669" stroke-width="2.5" stroke-dasharray="6,4"/>
    <polyline points="${actualPts}" fill="none" stroke="#dc2626" stroke-width="2.8"/>
    ${hoverCircles}
  `;

  const tooltip = document.getElementById("sites-tooltip");
  svg.querySelectorAll(".chart-pt").forEach((dot) => {
    dot.addEventListener("mouseenter", (e) => {
      const d = series[Number(dot.dataset.idx)];
      tooltip.innerHTML = `
        <strong>${d.label} (${d.tariff_band.replace("_", " ").toUpperCase()})</strong><br/>
        Actual: ${d.actual_kw} kW · Healthy: ${d.expected_kw} kW<br/>
        Wasted: ${d.waste_kw} kW (Rs ${d.tariff_rate}/kWh)
      `;
      tooltip.classList.remove("hidden");
      const rect = svg.getBoundingClientRect();
      tooltip.style.left = `${Math.min(rect.width - 190, Math.max(10, e.offsetX + 12))}px`;
      tooltip.style.top = `${Math.max(8, e.offsetY - 45)}px`;
    });
    dot.addEventListener("mouseleave", () => tooltip.classList.add("hidden"));
  });
}

// Building selector buttons
document.querySelectorAll("[data-site]").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("[data-site]").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    state.currentSiteId = btn.dataset.site;
    state.useCustomCsv = false;
    state.appliedFixes = [];
    document.getElementById("csv-status-banner").classList.add("hidden");
    refreshSiteAnalysis();
  });
});

document.getElementById("compressor-stress").addEventListener("input", (e) => {
  state.stressPct = Number(e.target.value);
  document.getElementById("stress-val").textContent = `${state.stressPct > 0 ? "+" : ""}${state.stressPct}%`;
  refreshSiteAnalysis();
});

document.getElementById("reset-fixes-btn").addEventListener("click", () => {
  state.appliedFixes = [];
  state.stressPct = 0;
  document.getElementById("compressor-stress").value = 0;
  document.getElementById("stress-val").textContent = "0%";
  refreshSiteAnalysis();
});

document.getElementById("csv-upload-input").addEventListener("change", (e) => {
  const file = e.target.files?.[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = async () => {
    try {
      const result = await apiPost("/api/sites/upload-csv", {
        csv_text: String(reader.result),
        site_name: file.name.replace(/\.csv$/i, ""),
        applied_fixes: [],
      });
      state.useCustomCsv = true;
      state.appliedFixes = [];
      state.siteData = result;
      document.querySelectorAll("[data-site]").forEach((b) => b.classList.remove("active"));
      const banner = document.getElementById("csv-status-banner");
      banner.textContent = `Analyzed uploaded meter CSV "${file.name}" — detected ${result.diagnostics.length} optimization opportunities.`;
      banner.classList.remove("hidden");
      renderSiteView();
      renderOverview();
    } catch (err) {
      alert(`CSV Error: ${err.message}`);
    }
  };
  reader.readAsText(file);
});

/* ==================== ENSAVER COMPUTE ==================== */
function getJobFormPayload(action) {
  const dur = Number(document.getElementById("duration-hours").value);
  let dead = Number(document.getElementById("deadline-hours").value);
  if (dead < dur) {
    dead = dur;
    document.getElementById("deadline-hours").value = dead;
    document.getElementById("dead-label").textContent = `${dead}h`;
  }
  return {
    action,
    job_name: document.getElementById("job-name").value,
    gpu_type: document.getElementById("gpu-type").value,
    duration_hours: dur,
    deadline_hours: dead,
    default_region: document.getElementById("default-region").value,
    residency: document.getElementById("residency").value,
    priority_mode: document.getElementById("priority-mode").value,
    fee_pct: Number(document.getElementById("biz-comp-share")?.value || 12),
  };
}

async function previewComputeJob() {
  const res = await apiPost("/api/compute/schedule", getJobFormPayload("preview"));
  renderComputePreview(res.job);
}

function renderComputePreview(job) {
  if (!job) return;
  const { baseline, recommended, savings, regional_alternatives } = job;

  document.getElementById("preview-subtitle").textContent = `${job.gpu_label} · ${job.duration_hours}h runtime`;
  document.getElementById("preview-slack-badge").textContent = `Finishes ${savings.slack_before_deadline_hours}h before deadline`;
  document.getElementById("preview-plain-english").textContent = job.plain_english;

  document.getElementById("base-region").textContent = `${baseline.region_name} (Now)`;
  document.getElementById("base-cost").textContent = fmtRs(baseline.total_inr);
  document.getElementById("base-co2").textContent = `${baseline.total_co2_kg} kg`;
  document.getElementById("base-intensity").textContent = `${baseline.avg_carbon_g_kwh} g/kWh`;

  document.getElementById("opt-region").textContent =
    `${recommended.region_name} (${String(recommended.start_hour_local).padStart(2, "0")}:00–${String(recommended.end_hour_local).padStart(2, "0")}:00)`;
  document.getElementById("opt-cost").textContent = fmtRs(recommended.total_inr);
  document.getElementById("opt-co2").textContent = `${recommended.total_co2_kg} kg`;
  document.getElementById("opt-intensity").textContent = `${recommended.avg_carbon_g_kwh} g/kWh`;

  document.getElementById("prev-save-inr").textContent = `${fmtRs(savings.cost_saved_inr)} (${savings.cost_saved_pct}%)`;
  document.getElementById("prev-save-co2").textContent = `${savings.co2_saved_kg} kg (${savings.co2_saved_pct}%)`;
  document.getElementById("prev-fee").textContent = fmtRs(savings.ensaver_fee_inr);
  document.getElementById("prev-net").textContent = fmtRs(savings.net_customer_profit_inr);

  const tbody = document.querySelector("#alternatives-table tbody");
  tbody.innerHTML = regional_alternatives
    .map(
      (a) => `
      <tr class="${a.is_recommended ? "rec-row" : ""}">
        <td>${a.region_name} ${a.is_recommended ? "★" : ""}</td>
        <td>${a.window_label} (+${a.start_offset_hours}h)</td>
        <td>${fmtRs(a.total_inr)}</td>
        <td>${a.total_co2_kg} kg</td>
        <td>${a.cost_saved_pct}% cost · ${a.co2_saved_pct}% CO₂</td>
      </tr>`
    )
    .join("");
}

function renderComputeQueue() {
  const comp = state.computeData;
  if (!comp) return;

  document.getElementById("queue-summary-text").textContent =
    `${comp.job_count} jobs · Batch saved ${fmtRs(comp.batch_saved_inr)} & ${comp.batch_co2_saved_kg} kg CO₂ (${comp.batch_co2_saved_pct}% cut)`;

  const list = document.getElementById("job-queue-list");
  list.innerHTML = comp.jobs
    .map((j) => {
      const startPct = (j.recommended.start_offset_hours / 24) * 100;
      const widthPct = (j.duration_hours / 24) * 100;
      const deadPct = (j.deadline_hours / 24) * 100;
      return `
      <div class="job-item">
        <div class="job-item-head">
          <strong>${j.job_name}</strong>
          <span class="badge badge-green">Saved ${fmtRs(j.savings.cost_saved_inr)} · ${j.savings.co2_saved_pct}% cleaner</span>
        </div>
        <div class="job-meta-row">
          <span>${j.baseline.region_name} → <strong>${j.recommended.region_name}</strong></span>
          <span>Window: +${j.recommended.start_offset_hours}h to +${j.recommended.end_offset_hours}h (Deadline: +${j.deadline_hours}h)</span>
        </div>
        <div class="job-timeline-track" title="Green/Blue = Scheduled Execution · Red Line = Deadline">
          <div class="job-run-bar" style="left:${startPct}%; width:${widthPct}%;"></div>
          <div class="job-deadline-marker" style="left:${Math.min(99, deadPct)}%;"></div>
        </div>
      </div>`;
    })
    .join("");
}

function renderRegionCarbonChart() {
  const matrix = state.regionMatrix;
  if (!matrix.length) return;

  const svg = document.getElementById("compute-carbon-chart");
  const W = 640;
  const H = 240;
  const pad = { top: 18, right: 16, bottom: 32, left: 48 };
  const plotW = W - pad.left - pad.right;
  const plotH = H - pad.top - pad.bottom;

  const colors = {
    "ap-south-1": "#dc2626",
    "ap-south-2": "#f59e0b",
    "ap-southeast-1": "#8b5cf6",
    "us-west-2": "#0284c7",
    "eu-north-1": "#059669",
    "ca-central-1": "#0d9488",
  };

  const maxCarb = 800;
  const xAt = (i) => pad.left + (i / 23) * plotW;
  const yAt = (c) => pad.top + plotH - (c / maxCarb) * plotH;

  let grid = "";
  for (let val = 0; val <= 800; val += 200) {
    const y = yAt(val);
    grid += `
      <line x1="${pad.left}" y1="${y}" x2="${W - pad.right}" y2="${y}" stroke="#e2e8f0" stroke-dasharray="3,3"/>
      <text x="${pad.left - 8}" y="${y + 4}" text-anchor="end" font-size="11" fill="#64748b">${val}</text>
    `;
  }
  let xLbl = "";
  for (let h = 0; h < 24; h += 4) {
    xLbl += `<text x="${xAt(h)}" y="${H - 8}" text-anchor="middle" font-size="11" fill="#64748b">${String(h).padStart(2, "0")}:00</text>`;
  }

  const lines = matrix
    .map((reg) => {
      const pts = reg.hourly.map((pt, i) => `${xAt(i).toFixed(1)},${yAt(pt.carbon_g_kwh).toFixed(1)}`).join(" ");
      return `<polyline points="${pts}" fill="none" stroke="${colors[reg.id] || "#334155"}" stroke-width="2.4"/>`;
    })
    .join("");

  svg.innerHTML = `
    ${grid}
    ${xLbl}
    <text x="14" y="${pad.top + plotH / 2}" transform="rotate(-90 14 ${pad.top + plotH / 2})" text-anchor="middle" font-size="11" fill="#64748b">gCO₂eq / kWh</text>
    ${lines}
  `;

  document.getElementById("compute-chart-legend").innerHTML = matrix
    .map(
      (reg) =>
        `<span><i class="dot" style="background:${colors[reg.id] || "#334155"}"></i>${reg.name} (${reg.avg_carbon}g avg)</span>`
    )
    .join("");
}

["duration-hours", "deadline-hours"].forEach((id) => {
  document.getElementById(id).addEventListener("input", () => {
    document.getElementById("dur-label").textContent = `${document.getElementById("duration-hours").value}h`;
    document.getElementById("dead-label").textContent = `${document.getElementById("deadline-hours").value}h`;
    previewComputeJob();
  });
});

["gpu-type", "default-region", "residency", "priority-mode"].forEach((id) => {
  document.getElementById(id).addEventListener("change", previewComputeJob);
});

document.getElementById("preview-job-btn").addEventListener("click", previewComputeJob);

document.getElementById("compute-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const res = await apiPost("/api/compute/schedule", getJobFormPayload("submit"));
  state.computeData = res.compute;
  renderComputePreview(res.job);
  renderComputeQueue();
  renderOverview();
  refreshBusinessSimulation();
});

document.getElementById("reset-queue-btn").addEventListener("click", async () => {
  const res = await apiPost("/api/compute/reset", {});
  state.computeData = res.compute;
  renderComputeQueue();
  renderOverview();
  refreshBusinessSimulation();
});

/* ==================== BUSINESS MODEL & PROOF ==================== */
async function refreshBusinessSimulation() {
  const siteSave = state.siteData?.summary?.potential_monthly_savings_inr || 64000;
  const compSave = state.computeData?.monthly_projected_savings_inr || 140000;
  const mode = document.querySelector('input[name="sites-mode"]:checked').value;

  document.getElementById("sites-share-wrap").classList.toggle("hidden", mode !== "gain_share");
  document.getElementById("sites-flat-wrap").classList.toggle("hidden", mode !== "flat_saas");

  const payload = {
    sites_monthly_savings_inr: siteSave,
    compute_monthly_savings_inr: compSave,
    sites_pricing_mode: mode,
    sites_share_pct: Number(document.getElementById("biz-sites-share").value),
    sites_flat_fee_inr: Number(document.getElementById("biz-sites-flat").value),
    num_buildings: Number(document.getElementById("biz-num-buildings").value),
    compute_subscription_inr: Number(document.getElementById("biz-comp-sub").value),
    compute_share_pct: Number(document.getElementById("biz-comp-share").value),
    total_sites_customers: Number(document.getElementById("biz-cust-sites").value),
    total_compute_customers: Number(document.getElementById("biz-cust-comp").value),
  };

  document.getElementById("biz-sites-share-val").textContent = `${payload.sites_share_pct}%`;
  document.getElementById("biz-sites-flat-val").textContent = fmtRs(payload.sites_flat_fee_inr);
  document.getElementById("biz-num-buildings-val").textContent = payload.num_buildings;
  document.getElementById("biz-comp-sub-val").textContent = fmtRs(payload.compute_subscription_inr);
  document.getElementById("biz-comp-share-val").textContent = `${payload.compute_share_pct}%`;
  document.getElementById("biz-cust-sites-val").textContent = payload.total_sites_customers;
  document.getElementById("biz-cust-comp-val").textContent = payload.total_compute_customers;

  const res = await apiPost("/api/business/simulate", payload);
  const roi = res.customer_roi;
  const scale = res.startup_scale;

  document.getElementById("biz-gross-save").textContent = `${fmtRs(roi.total_gross_savings_inr)}/mo`;
  document.getElementById("biz-ensaver-fee").textContent = `${fmtRs(roi.total_ensaver_fee_inr)}/mo`;
  document.getElementById("biz-net-kept").textContent = `${fmtRs(roi.net_customer_kept_inr)}/mo`;
  document.getElementById("biz-keeps-pct").textContent = `${roi.customer_keeps_pct}%`;
  document.getElementById("biz-roi-mult").textContent = `${roi.roi_multiple}x ROI`;

  const custW = Math.max(10, Math.min(95, roi.customer_keeps_pct));
  document.getElementById("biz-bar-cust").style.width = `${custW}%`;
  document.getElementById("biz-bar-fee").style.width = `${100 - custW}%`;

  document.getElementById("biz-mrr").textContent = `${fmtRs(scale.mrr_inr)}/mo`;
  document.getElementById("biz-arr").textContent = `${fmtRs(scale.arr_inr)} (Rs ${scale.arr_crores} Cr ARR)`;

  // Populate M&V Proof Ledger
  const siteSum = state.siteData?.summary;
  const compSum = state.computeData;
  const ledger = document.getElementById("mv-ledger-body");
  if (siteSum && compSum) {
    ledger.innerHTML = `
      <tr>
        <td><strong>Ensaver Sites</strong> (${state.siteData.site.name})</td>
        <td>${fmtRs(siteSum.unfixed_monthly_bill_inr)}/mo</td>
        <td>${fmtRs(siteSum.clean_baseline_bill_inr)}/mo</td>
        <td class="accent-green"><strong>${fmtRs(siteSum.potential_monthly_savings_inr)}/mo</strong> (${fmtNum(siteSum.potential_co2_kg_month)} kg CO₂)</td>
      </tr>
      <tr>
        <td><strong>Ensaver Compute</strong> (${compSum.job_count} cloud jobs/run-rate)</td>
        <td>${fmtRs(compSum.batch_baseline_inr * 18)}/mo</td>
        <td>${fmtRs(compSum.batch_optimized_inr * 18)}/mo</td>
        <td class="accent-blue"><strong>${fmtRs(compSum.monthly_projected_savings_inr)}/mo</strong> (${fmtNum(compSum.monthly_projected_co2_kg)} kg CO₂)</td>
      </tr>
    `;
  }
}

document.querySelectorAll('input[name="sites-mode"], #biz-sites-share, #biz-sites-flat, #biz-num-buildings, #biz-comp-sub, #biz-comp-share, #biz-cust-sites, #biz-cust-comp')
  .forEach((el) => el.addEventListener("input", refreshBusinessSimulation));

/* ==================== INIT ==================== */
async function bootstrap() {
  const ov = await apiGet("/api/overview");
  state.overview = ov;
  state.siteData = ov.default_site;
  state.computeData = ov.compute;
  state.regionMatrix = ov.region_matrix;

  renderOverview();
  renderSiteView();
  renderRegionCarbonChart();
  renderComputeQueue();
  if (ov.compute.jobs.length > 0) {
    renderComputePreview(ov.compute.jobs[0]);
  }
  refreshBusinessSimulation();
}

bootstrap().catch((err) => {
  console.error("Failed to initialize Ensaver:", err);
});

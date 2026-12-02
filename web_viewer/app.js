// Neuro MRXCT 뷰어. NiiVue 0.69.0 (BSD-2) 사용.
import { Niivue, SHOW_RENDER, MULTIPLANAR_TYPE } from "./lib/niivue.js";

const $ = (s) => document.querySelector(s);
const TUMOR = { 1: ["괴사", "NCR", [127, 29, 29]], 2: ["부종", "SNFH", [250, 204, 21]], 3: ["조영증강", "ET", [220, 38, 38]] };
const DIFF = { 1: ["일치", [148, 163, 184]], 2: ["AI만 (과검출)", [249, 115, 22]], 3: ["정답만 (놓침)", [59, 130, 246]] };
const SOURCE_KO = { ai: "AI", gt: "정답", diff: "AI" };
const SPLIT_KO = { test_internal: "내부 시험", test_external: "외부 기관 시험", upload: "업로드" };
const CT_WIN = { brain: [0, 80], wide: [-160, 240] };        // HU. 뼈가 없어 뼈 창은 두지 않는다
// 볼륨 순서: 0 배경, 1 구조물, 2 AI 종양, 3 정답 종양, 4 차이
const V = { bg: 0, anat: 1, ai: 2, gt: 3, diff: 4 };      // 그 뒤는 있을 때만: margin, unc (state.vi에 위치 저장)
const UNC = { 1: ["WT 경계", [196, 181, 253]], 2: ["TC", [167, 139, 250]], 3: ["ET", [124, 58, 237]] };
const REG_KO = { WT: "전체 종양", TC: "종양 중심", ET: "조영증강" };
const MARGIN = { 1: ["5 mm", [56, 189, 248]], 2: ["10 mm", [129, 140, 248]], 3: ["20 mm", [192, 132, 252]] };
const RESEARCH = new URLSearchParams(location.search).has("research");   // ?research 를 붙이면 정답·차이·모델 정보가 보인다
const FOOTER = "연구용 데모 · 진단 목적 아님 · Segmentation SegResNet (BraTS 2023 GLI) · Atlas FastSurfer·HypVINN · sCT SynthRAD2023 학습 모델 · Viewer NiiVue";

const state = { cases: [], c: null, bg: "t1c", source: "ai", mode: "mr", win: "brain", layout: "quad",
  show2d: new Set(), show3d: new Set(), meshes: new Map(), opTumor: 0.6, opAnat: 0.45, clip: false, lens: 220, mouse: null, showMargin: false, showUnc: false, vi: {} };

const OPTS = {
  backColor: [0.02, 0.03, 0.05, 1], crosshairColor: [0.2, 0.85, 1, 1], show3Dcrosshair: true,
  multiplanarShowRender: SHOW_RENDER.ALWAYS, multiplanarLayout: MULTIPLANAR_TYPE.GRID, multiplanarEqualSize: true,
  isColorbar: false, meshThicknessOn2D: 0, meshXRay: 0.6, dragAndDropEnabled: false, isOrientCube: true,
  clipPlaneColor: [0.3, 0.6, 1, 0.12], logLevel: "warn",
};
const nv = new Niivue(OPTS);
const lens = new Niivue({ ...OPTS, isOrientCube: false, crosshairColor: [0.2, 0.85, 1, 0] });   // MR + CT 렌즈용

function labelColormap(entries) {
  const cm = { R: [0], G: [0], B: [0], A: [0], I: [0], labels: [""] };
  for (const [i, rgb, a, name] of entries) {
    cm.I.push(i); cm.R.push(rgb[0]); cm.G.push(rgb[1]); cm.B.push(rgb[2]); cm.A.push(a); cm.labels.push(name);
  }
  return cm;
}
const fmt = (x, d = 1) => (x === null || x === undefined || Number.isNaN(x) ? "–" : Number(x).toFixed(d));
const dataUrl = (f) => `data/${state.c.case_id}/${f}`;
const hasCt = () => !!(state.c && state.c.ct);
const tumorCm = () => labelColormap(Object.entries(TUMOR).map(([k, v]) => [Number(k), v[2], 255, v[0]]));
const diffCm = () => labelColormap(Object.entries(DIFF).map(([k, v]) => [Number(k), v[1], 255, v[0]]));

async function init() {
  document.body.classList.toggle("research-mode", RESEARCH);
  await nv.attachTo("gl");
  await lens.attachTo("gl-lens");
  nv.setSliceType(nv.sliceTypeMultiplanar); lens.setSliceType(lens.sliceTypeMultiplanar);
  nv.broadcastTo(lens, { "2d": true, "3d": true });
  nv.onLocationChange = showCursor;
  const idx = await (await fetch("cases.json")).json();
  state.cases = idx.cases;
  $("#footer").textContent = FOOTER;
  const sel = $("#case-select");
  for (const c of state.cases) {
    const o = document.createElement("option");
    o.value = c.case_id;
    o.textContent = optionText(c);
    sel.appendChild(o);
  }
  sel.onchange = () => loadCase(sel.value);
  bindControls(); setupUpload();
  await loadCase(state.cases[0].case_id);
}

function bgEntry(kind) {
  if (kind === "ct") { const [lo, hi] = CT_WIN[state.win]; return { url: dataUrl(state.c.ct.sct), colormap: "gray", cal_min: lo, cal_max: hi }; }
  return { url: dataUrl(state.c.images[state.bg]), colormap: "gray" };
}
function volumeList(kind) {
  const c = state.c;
  return [bgEntry(kind),
    { url: dataUrl(c.volumes.anatomy), opacity: state.opAnat },
    { url: dataUrl(c.volumes.ai), opacity: state.opTumor },
    { url: dataUrl(c.volumes.gt), opacity: 0 },
    { url: dataUrl(c.volumes.diff), opacity: 0 },
    ...extraVolumes().map(([, f]) => ({ url: dataUrl(f), opacity: 0 }))];
}
function extraVolumes() {
  const k = state.c.clinical || {}, out = [];
  if (k.margin_file) out.push(["margin", k.margin_file]);
  if (k.uncertainty && k.uncertainty.file) out.push(["unc", k.uncertainty.file]);
  state.vi = Object.fromEntries(out.map(([n], i) => [n, 5 + i]));
  return out;
}
function setWindow(inst) {
  const [lo, hi] = CT_WIN[state.win];
  inst.volumes[V.bg].cal_min = lo; inst.volumes[V.bg].cal_max = hi;
}

async function loadCase(id) {
  $("#status-badge").textContent = "불러오는 중";
  state.c = await (await fetch(`data/${id}/case.json`)).json();
  if (!hasCt() && state.mode !== "mr") state.mode = "mr";
  for (const m of [...nv.meshes]) nv.removeMesh(m);
  state.meshes.clear();
  state.show2d = new Set(state.c.structures.filter((s) => s.default2d).map((s) => s.id));
  state.show3d = new Set(state.c.structures.filter((s) => s.default3d && s.mesh).map((s) => s.id));
  state.showUnc = uncertaintyFlag(); $("#show-unc").checked = state.showUnc;
  $("#show-unc").disabled = !(state.c.clinical && state.c.clinical.uncertainty);
  await reloadVolumes(false);
  await syncMeshes();
  renderStructureList(); renderPanels(); renderMode();
  const les = state.c.lesions.ai[0] || state.c.lesions.gt[0];
  if (les) jumpTo(les.center_mm);
}

async function reloadVolumes(keepPos = true) {
  const pos = keepPos ? [...nv.scene.crosshairPos] : null;
  await nv.loadVolumes(volumeList(state.mode === "ct" ? "ct" : "mr"));
  if (state.mode === "ct") setWindow(nv);
  if (state.mode === "fuse") { await lens.loadVolumes(volumeList("ct")); setWindow(lens); }
  applyLayers();
  if (pos) { nv.scene.crosshairPos = pos; lens.scene.crosshairPos = [...pos]; }
  nv.updateGLVolume();
}

function applyLayers() {
  const anat = state.c.structures.map((s) => [s.id, s.color, state.show2d.has(s.id) ? 255 : 0, s.name_ko]);
  const insts = state.mode === "fuse" ? [nv, lens] : [nv];
  for (const inst of insts) {
    if (inst.volumes.length < 5) continue;
    inst.volumes[V.anat].setColormapLabel(labelColormap(anat));
    inst.volumes[V.ai].setColormapLabel(tumorCm());
    inst.volumes[V.gt].setColormapLabel(tumorCm());
    inst.volumes[V.diff].setColormapLabel(diffCm());
    inst.volumes[V.anat].opacity = inst === lens ? 0 : state.opAnat;
    for (const k of ["ai", "gt", "diff"]) inst.volumes[V[k]].opacity = state.source === k ? state.opTumor : 0;
    const vm = state.vi.margin, vu = state.vi.unc;
    if (vm !== undefined && inst.volumes[vm]) {
      inst.volumes[vm].setColormapLabel(labelColormap(Object.entries(MARGIN).map(([k, v]) => [Number(k), v[1], 255, v[0]])));
      inst.volumes[vm].opacity = state.showMargin ? 0.35 : 0;
    }
    if (vu !== undefined && inst.volumes[vu]) {
      inst.volumes[vu].setColormapLabel(labelColormap(Object.entries(UNC).map(([k, v]) => [Number(k), v[1], 255, v[0]])));
      inst.volumes[vu].opacity = state.showUnc ? 0.75 : 0;
    }
    inst.updateGLVolume();
  }
  renderLegend();
}

function wantedMeshes() {
  const c = state.c, want = new Map();
  const src = state.source === "gt" ? "gt" : "ai";
  for (const [k, f] of Object.entries(c.tumor_meshes[src])) {
    if (!f) continue;
    const t = Object.values(TUMOR).find((v) => v[1] === (k === "ED" ? "SNFH" : k));     // 메시 파일 이름은 ED
    want.set(`${src}:${k}`, { url: dataUrl(f), rgba255: [...t[2], 255], opacity: k === "ED" ? 0.3 : 1 });
  }
  for (const s of c.structures) {
    if (s.mesh && state.show3d.has(s.id))
      want.set(`s:${s.id}`, { url: dataUrl(s.mesh), rgba255: [...s.color, 255], opacity: s.group === "lobe" ? 0.25 : 0.9 });
  }
  return want;
}
async function syncMeshes() {
  const want = wantedMeshes();
  for (const [key, mesh] of state.meshes) if (!want.has(key)) { nv.removeMesh(mesh); state.meshes.delete(key); }
  for (const [key, opt] of want) {
    if (state.meshes.has(key)) continue;
    try { state.meshes.set(key, await nv.addMeshFromUrl(opt)); } catch (e) { console.warn("메시 실패", opt.url, e); }
  }
  nv.drawScene();
}

function jumpTo(mm) {
  nv.scene.crosshairPos = nv.mm2frac(mm);
  lens.scene.crosshairPos = [...nv.scene.crosshairPos];
  nv.updateGLVolume();
  const vals = nv.volumes.map((v) => { const vox = v.mm2vox(mm); return { value: v.getValue(vox[0], vox[1], vox[2]) }; });
  showCursor({ mm, values: vals });
}

function showCursor(d) {
  if (!state.c || !d.values) return;
  const val = (i) => (d.values[i] ? Math.round(d.values[i].value) : 0);
  const s = state.c.structures.find((x) => x.id === val(V.anat));
  const tname = (v) => (TUMOR[v] ? TUMOR[v][0] : "–");
  const parts = [];
  if (d.mm) parts.push(`${fmt(d.mm[0], 0)}, ${fmt(d.mm[1], 0)}, ${fmt(d.mm[2], 0)} mm`);
  parts.push(s ? s.name_ko : "–");
  parts.push(`종양 ${tname(val(V.ai))}`);
  if (RESEARCH) parts.push(`정답 ${tname(val(V.gt))}`);
  if (state.mode === "ct") parts.push(`CT ${val(V.bg)} HU`);
  $("#cursor-info").textContent = parts.join("  |  ");
}

// ---------- 영상 모드 (MR / CT / MR + CT 렌즈) ----------
function renderMode() {
  const ct = hasCt();
  document.querySelectorAll("#mode-group button").forEach((b) => {
    b.classList.toggle("on", b.dataset.mode === state.mode);
    b.disabled = b.dataset.mode !== "mr" && !ct;
  });
  $("#mr-row").hidden = state.mode === "ct";
  $("#ct-row").hidden = state.mode === "mr";
  $("#lens-row").hidden = state.mode !== "fuse";
  $("#gl-lens").style.display = state.mode === "fuse" ? "block" : "none";
  $("#lens-frame").hidden = true;
  const tag = $("#mode-tag");
  tag.hidden = state.mode === "mr";
  tag.textContent = state.mode === "ct" ? "sCT (AI 합성 CT) · 골 구조 미포함 · 참고용" : "Fusion · 창 안 sCT / 바깥 MR";
  $("#mode-note").textContent = !ct ? "이 환자는 sCT가 없습니다." :
    state.mode === "mr" ? "sCT: T1 Gd로 합성한 AI 예측 CT" :
    state.mode === "ct" ? "종양 윤곽은 MR과 같은 좌표에 표시됩니다." : "마우스를 따라 sCT 창이 이동합니다.";
  const t = ct && state.c.ct.test;
  document.querySelector('#mode-group button[data-mode="ct"]').title = t ? `sCT · 외부 시험 MAE ${fmt(t.MAE_HU[0])} HU (뇌 실질)` : "";
  updateLens();
}

function updateLens() {
  const frame = $("#lens-frame"), lc = $("#gl-lens");
  if (state.mode !== "fuse" || !state.mouse) { lc.style.clipPath = "inset(100% 100% 100% 100%)"; frame.hidden = true; return; }
  const box = $("#center").getBoundingClientRect(), r = state.lens / 2;
  const x = state.mouse[0], y = state.mouse[1];
  const t = Math.max(y - r, 0), l = Math.max(x - r, 0), b = Math.max(box.height - (y + r), 0), rr = Math.max(box.width - (x + r), 0);
  lc.style.clipPath = `inset(${t}px ${rr}px ${b}px ${l}px)`;
  Object.assign(frame.style, { left: `${x - r}px`, top: `${y - r}px`, width: `${state.lens}px`, height: `${state.lens}px` });
  frame.hidden = false;
}

async function setMode(m) {
  if (m !== "mr" && !hasCt()) return;
  state.mode = m; renderMode(); await reloadVolumes(true);
}

// ---------- 오른쪽 패널 ----------
function renderLegend() {
  const items = state.source === "diff" ? Object.values(DIFF).map((v) => [v[0], v[1]]) : Object.values(TUMOR).map((v) => [`${v[0]} ${v[1]}`, v[2]]);
  const sw = ([n, c]) => `<span><span class="sw" style="background:rgb(${c})"></span>${n}</span>`;
  $("#tumor-legend").innerHTML = items.map(sw).join("");
  $("#margin-legend").innerHTML = Object.values(MARGIN).map(sw).join("");
  $("#margin-legend").hidden = !state.showMargin;
  $("#unc-legend").innerHTML = Object.values(UNC).map(sw).join("");
  $("#unc-legend").hidden = !state.showUnc;
}

function renderStructureList() {
  const box = $("#structure-list"); box.innerHTML = "";
  for (const s of state.c.structures) {
    const row = document.createElement("div");
    row.className = "srow" + (s.volume_ml < 0.05 ? " missing" : "");
    row.innerHTML = `<span><span class="sw" style="background:rgb(${s.color})"></span>${s.name_ko}</span>
      <span class="vol">${fmt(s.volume_ml, 1)} mL</span>
      <input type="checkbox" title="2D 표시" ${state.show2d.has(s.id) ? "checked" : ""}>
      <input type="checkbox" title="3D 표시" ${state.show3d.has(s.id) ? "checked" : ""} ${s.mesh ? "" : "disabled"}>`;
    const [c2, c3] = row.querySelectorAll("input");
    c2.onchange = () => { c2.checked ? state.show2d.add(s.id) : state.show2d.delete(s.id); applyLayers(); };
    c3.onchange = async () => { c3.checked ? state.show3d.add(s.id) : state.show3d.delete(s.id); await syncMeshes(); };
    box.appendChild(row);
  }
}

const pct = (x) => (x === null || x === undefined ? "–" : `${Math.round(x * 100)}%`);
const kv = (k, v, cls = "") => `<div class="kv ${cls}"><span>${k}</span><b>${v}</b></div>`;
function nearTag(x) {
  if (x === null || x === undefined) return `<span class="tag clear">–</span>`;
  if (x <= 1) return `<span class="tag touch">접촉</span>`;
  if (x < 5) return `<span class="tag close">&lt; 5 mm</span>`;
  return `<span class="tag clear">≥ 5 mm</span>`;
}

function jumpToSlice(z) {
  const f = nv.vox2frac([0, 0, z]); const pos = [...nv.scene.crosshairPos]; pos[2] = f[2];
  nv.scene.crosshairPos = pos; lens.scene.crosshairPos = [...pos]; nv.updateGLVolume();
}

function renderPanels() {
  const c = state.c, r = c.review, review = r.status === "검토 필요", k = c.clinical || {};
  const badge = $("#status-badge");
  badge.textContent = review ? "확인 필요" : "AI 분할 완료";
  badge.className = "badge " + (review ? "review" : "ok");
  $("#case-reason").textContent = c.uploaded ? `업로드 · 처리 ${fmt(c.processing_seconds, 0)}초` : RESEARCH ? `${c.reason} · ${SPLIT_KO[c.split] || c.split} · 기관 ${c.site}` : `기관 ${c.site}`;
  const u = k.uncertainty, msgs = [];
  for (const x of r.reasons) {
    if (x.startsWith("AI 모델")) msgs.push(`앙상블 불일치 높음${u ? ` (최저 일치: ${u.lowest_ko})` : ""}. AI 불확실 영역(보라색)의 경계를 확인하세요.`);
    else if (x.startsWith("구조물")) { const m = x.match(/(\d+)%/); msgs.push(`Atlas 커버리지 ${m ? m[1] : "?"}%. OAR 위치와 거리를 확인하세요.`); }
    else msgs.push(x);
  }
  $("#review-alert").hidden = !msgs.length;
  $("#review-alert").innerHTML = msgs.map((m) => `<div>⚠ ${m}</div>`).join("") +
    (u && uncertaintyFlag() ? `<button class="mini" id="unc-toggle">${state.showUnc ? "불확실 영역 끄기" : "불확실 영역 켜기"}</button>` : "");
  if ($("#unc-toggle")) $("#unc-toggle").onclick = () => setUnc(!state.showUnc);

  const T = k.volumes_ml || c.tumor_ml.ai, loc = (k.location || []).filter(([, v]) => v >= 0.05);
  const et = k.et_axial;
  $("#summary").innerHTML =
    kv("위치", `${k.hemisphere || "–"} · ${loc.map(([n, v]) => `${n} ${pct(v)}`).join(", ") || "–"}`) +
    kv("병변 수 (≥ 1 mL)", `${k.n_lesions ?? c.lesions.ai.length}`) +
    kv("WT 전체 종양", `${fmt(T.WT)} mL`) +
    kv("TC 종양 중심 (NCR + ET)", `${fmt(T.TC)} mL`) +
    kv("ET 조영증강", `${fmt(T.ET)} mL`) +
    kv("괴사 분율 (NCR / TC)", pct(k.necrosis_ratio)) +
    (et ? kv("ET 이차원 계측", `${fmt(et.long_mm)} × ${fmt(et.short_mm)} mm<button class="mini" id="et-slice">Axial ${et.slice}</button>`) : "") +
    (u ? `<div class="kv"><span>앙상블 일치도 (Dice)</span><span class="chips">${["WT", "TC", "ET"].map((g) =>
        `<span class="chip ${g === u.lowest && uncertaintyFlag() ? "low" : ""}" title="${REG_KO[g]}">${g} ${fmt(u.agree[g], 2)}</span>`).join("")}</span></div>` : "") +
    `<div class="muted small note">이차원 계측: ET 최대 axial 단면의 장경 × 단경 (타원 근사). 앙상블 일치도: 독립 학습 모델 3개 간 평균 Dice.</div>`;
  if (et) $("#et-slice").onclick = () => jumpToSlice(et.slice);

  $("#nearby-table").innerHTML = `<tr><th>OAR</th><th>TC</th><th>WT</th><th></th></tr>` + ((k.nearby || []).length ? "" : `<tr><td class="muted">Atlas 없음</td></tr>`) +
    (k.nearby || []).map((n) => `<tr><td>${n.name}</td><td>${fmt(n.tc_mm)}</td><td>${fmt(n.wt_mm)}</td><td>${nearTag(n.tc_mm)}</td></tr>`).join("");

  const names = ["뇌간", "뇌실", "시삭", "심부 회백질"];
  $("#margin-table").innerHTML = `<tr><th>마진</th><th>체적 mL</th><th>포함 OAR (mL)</th></tr>` +
    (k.margins || []).map((m) => {
      const inside = names.filter((n) => m.structures_ml[n] >= 0.1).map((n) => `${n} ${fmt(m.structures_ml[n])}`).join(", ") || "없음";
      return `<tr><td>+${m.mm} mm</td><td>${fmt(m.volume_ml)}</td><td style="text-align:left">${inside}</td></tr>`;
    }).join("");

  renderLesions(); renderFollowup(); renderResearch();
}

function renderLesions() {
  const src = state.source === "gt" ? "gt" : "ai";
  const list = state.c.lesions[src], box = $("#lesion-list");
  box.innerHTML = list.length ? "" : `<div class="muted small">1 mL 이상 병변 없음</div>`;
  list.forEach((l, i) => {
    const el = document.createElement("button");
    el.className = "lesion"; el.title = `ET ${fmt(l.ET_ml)} mL · 병변 위치로 이동`;
    el.innerHTML = `<span><b>#${i + 1}</b> ${l.main_location}</span><span>WT ${fmt(l.volume_ml)} mL</span>`;
    el.onclick = () => jumpTo(l.center_mm);
    box.appendChild(el);
  });
}

async function renderFollowup() {
  const id = state.c.case_id, key = id.slice(0, -4);
  const other = state.cases.find((x) => x.case_id !== id && x.case_id.startsWith(key));
  $("#followup").hidden = !other;
  if (!other) return;
  const o = await (await fetch(`data/${other.case_id}/case.json`)).json();
  const a = state.c.tumor_ml.ai, b = o.tumor_ml.ai;
  const ch = (x, y) => (y > 0 ? `${x >= y ? "+" : ""}${Math.round((x / y - 1) * 100)}%` : "–");
  $("#followup-body").innerHTML =
    `<table><tr><th></th><th>현 검사</th><th>비교 검사</th><th>변화율</th></tr>` +
    [["WT", "WT"], ["TC", "TC"], ["ET", "ET"]].map(([n, k]) =>
      `<tr><td>${n}</td><td>${fmt(a[k])}</td><td>${fmt(b[k])}</td><td>${ch(a[k], b[k])}</td></tr>`).join("") + `</table>` +
    `<div class="kv" style="margin-top:6px"><span class="muted">비교 검사 ${other.case_id.replace("BraTS-GLI-", "")}</span><button class="mini" id="open-other">열기</button></div>` +
    `<div class="muted small note">촬영 일자 정보가 없어 진행·호전은 판정하지 않습니다.</div>`;
  $("#open-other").onclick = () => { $("#case-select").value = other.case_id; loadCase(other.case_id); };
}

function renderResearch() {
  if (!RESEARCH) return;
  const c = state.c, r = c.review, T = c.tumor_ml, m = c.metrics;
  document.querySelectorAll('#source-group button[data-source="gt"], #source-group button[data-source="diff"]').forEach((b) => (b.disabled = c.has_gt === false));
  if (!T.gt) { $("#volume-table").innerHTML = ""; $("#metric-table").innerHTML = ""; $("#review").innerHTML = kv("모델 간 불일치", fmt(r.uncertainty, 3)); return; }
  $("#review").innerHTML = kv("모델 간 불일치", fmt(r.uncertainty, 3)) + kv("검토 기준", `${fmt(r.threshold, 3)} 이상`, "muted");
  const rows = [["NCR", "괴사"], ["ED", "부종"], ["ET", "조영증강"], ["TC", "종양 중심"], ["WT", "전체 종양"]];
  $("#volume-table").innerHTML = `<tr><th>부피 mL</th><th>정답</th><th>AI</th><th>차이</th></tr>` +
    rows.map(([k, n]) => `<tr><td>${n}</td><td>${fmt(T.gt[k])}</td><td>${fmt(T.ai[k])}</td><td>${fmt(T.ai[k] - T.gt[k])}</td></tr>`).join("");
  $("#metric-table").innerHTML = `<tr><th>점수</th><th>WT</th><th>TC</th><th>ET</th></tr>` +
    `<tr><td>Dice</td><td>${fmt(m.WT_Dice, 3)}</td><td>${fmt(m.TC_Dice, 3)}</td><td>${fmt(m.ET_Dice, 3)}</td></tr>` +
    `<tr><td>HD95</td><td>${fmt(m.WT_HD95)}</td><td>${fmt(m.TC_HD95)}</td><td>${fmt(m.ET_HD95)}</td></tr>`;
  const t = c.ct && c.ct.test;
  $("#ct-info").innerHTML = t ? kv("CT 외부 시험 MAE", `${fmt(t.MAE_HU[0])} HU (${fmt(t.MAE_HU[1])}–${fmt(t.MAE_HU[2])})`) + kv("비교 기준", `${fmt(t.baseline_MAE_HU[0])} HU`, "muted") : "";
}

function uncertaintyFlag() {
  return !!(state.c && state.c.review.reasons.some((x) => x.startsWith("AI 모델")));
}
function setUnc(on) {
  state.showUnc = on; $("#show-unc").checked = on; applyLayers();
  if ($("#unc-toggle")) $("#unc-toggle").textContent = on ? "불확실 영역 끄기" : "불확실 영역 켜기";
}

function summaryText() {
  const c = state.c, k = c.clinical || {}, T = k.volumes_ml || c.tumor_ml.ai, et = k.et_axial;
  const lines = [`[Neuro MRXCT 병변 요약] ${c.case_id}`,
    `위치: ${k.hemisphere} · ${(k.location || []).filter(([, v]) => v >= 0.05).map(([n, v]) => `${n} ${pct(v)}`).join(", ")}`,
    `병변 ${k.n_lesions}개 · WT ${fmt(T.WT)} mL · TC ${fmt(T.TC)} mL · ET ${fmt(T.ET)} mL · 괴사 분율 ${pct(k.necrosis_ratio)}`];
  if (et) lines.push(`ET 이차원 계측: ${fmt(et.long_mm)} × ${fmt(et.short_mm)} mm (axial ${et.slice})`);
  lines.push("OAR 최소 거리 (TC 기준): " + (k.nearby || []).map((n) => `${n.name} ${fmt(n.tc_mm)} mm`).join(", "));
  lines.push("TC 마진 체적: " + (k.margins || []).map((m) => `+${m.mm} mm ${fmt(m.volume_ml)} mL`).join(", "));
  const u = k.uncertainty;
  if (u) lines.push(`앙상블 일치도 (Dice): WT ${fmt(u.agree.WT, 2)} · TC ${fmt(u.agree.TC, 2)} · ET ${fmt(u.agree.ET, 2)}`);
  for (const x of c.review.reasons) lines.push(x.startsWith("AI 모델") ? `※ 앙상블 불일치 높음 (${u ? u.lowest_ko : ""}). 경계 확인 필요` : `※ ${x}`);
  lines.push("AI 자동 분할 결과 · 진단 목적 아님");
  return lines.join("\n");
}

// ---------- 조작 ----------
function bindControls() {
  const group = (sel, attr, fn) => {
    const btns = document.querySelectorAll(`${sel} button[data-${attr}]`);
    btns.forEach((b) => (b.onclick = async () => {
      if (b.disabled) return;
      btns.forEach((x) => x.classList.remove("on")); b.classList.add("on");
      await fn(b.dataset[attr]);
    }));
  };
  group("#mode-group", "mode", setMode);
  group("#bg-group", "bg", async (v) => { state.bg = v; await reloadVolumes(true); });
  group("#win-group", "win", async (v) => {
    state.win = v;
    if (state.mode === "ct") { setWindow(nv); nv.updateGLVolume(); }
    if (state.mode === "fuse") { setWindow(lens); lens.updateGLVolume(); }
  });
  group("#source-group", "source", async (v) => { state.source = v; applyLayers(); renderLesions(); await syncMeshes(); });
  $("#show-margin").onchange = (e) => { state.showMargin = e.target.checked; applyLayers(); };
  $("#show-unc").onchange = (e) => setUnc(e.target.checked);
  $("#copy-btn").onclick = async () => {
    const t = summaryText();
    try { await navigator.clipboard.writeText(t); $("#copy-btn").textContent = "복사됨"; setTimeout(() => ($("#copy-btn").textContent = "소견 복사"), 1500); }
    catch { window.prompt("아래 내용을 복사하세요", t); }
  };
  $("#print-btn").onclick = () => window.print();
  group("#layout-group", "layout", async (v) => {
    state.layout = v;
    const st = v === "axial" ? nv.sliceTypeAxial : nv.sliceTypeMultiplanar;
    nv.setSliceType(st); lens.setSliceType(st);
  });
  document.querySelectorAll("#view-group button[data-az]").forEach((b) =>
    (b.onclick = () => nv.setRenderAzimuthElevation(Number(b.dataset.az), Number(b.dataset.el))));
  $("#clip-btn").onclick = (e) => {
    state.clip = !state.clip; e.target.classList.toggle("on", state.clip);
    nv.setClipPlane(state.clip ? [0, 180, 0] : [2, 0, 0]);
  };
  $("#op-tumor").oninput = (e) => { state.opTumor = Number(e.target.value); applyLayers(); };
  $("#op-anat").oninput = (e) => { state.opAnat = Number(e.target.value); applyLayers(); };
  $("#op-xray").oninput = (e) => { nv.opts.meshXRay = Number(e.target.value); nv.drawScene(); };
  $("#lens-size").oninput = (e) => { state.lens = Number(e.target.value); updateLens(); };
  const center = $("#center");
  center.addEventListener("mousemove", (e) => {
    const b = center.getBoundingClientRect(); state.mouse = [e.clientX - b.left, e.clientY - b.top]; updateLens();
  });
  center.addEventListener("mouseleave", () => { state.mouse = null; updateLens(); });
  window.__nmx = { nv, lens, state, setMode };          // 시험용
}

function optionText(c) {
  return `${c.status === "검토 필요" ? "⚠ " : ""}${c.case_id.replace("BraTS-GLI-", "")}${c.uploaded ? " · 업로드" : RESEARCH ? ` · ${c.reason}` : ""}`;
}

// ---------- MR 업로드 ----------
async function setupUpload() {
  let steps = [];
  try { const h = await (await fetch("api/health")).json(); steps = h.steps || []; } catch { return; }   // 정적 서버에서는 업로드 버튼을 숨긴다
  $("#upload-open").hidden = false;
  const modal = $("#upload-modal"), form = $("#upload-form"), msg = $("#upload-msg"), ol = $("#upload-steps");
  const drawSteps = (cur, done) => (ol.innerHTML = steps.map((s, i) => `<li class="${done || i < cur ? "done" : i === cur ? "now" : ""}">${s}</li>`).join(""));
  $("#upload-open").onclick = () => { modal.hidden = false; msg.textContent = ""; msg.className = "small"; drawSteps(-1); };
  $("#upload-cancel").onclick = () => (modal.hidden = true);
  form.onsubmit = async (e) => {
    e.preventDefault(); $("#upload-submit").disabled = true; msg.className = "small"; msg.textContent = "업로드 중…";
    try {
      const r = await fetch("api/upload", { method: "POST", body: new FormData(form) });
      const j = await r.json(); if (!r.ok) throw new Error(j.detail || "업로드 실패");
      while (true) {
        await new Promise((res) => setTimeout(res, 2000));
        const s = await (await fetch(`api/jobs/${j.job_id}`, { cache: "no-store" })).json();
        drawSteps(s.step, s.status === "done");
        msg.textContent = s.status === "running" ? s.message : s.status === "queued" ? "대기 중 (다른 분석 진행 중)" : "";
        if (s.status === "error") throw new Error(s.error);
        if (s.status === "done") {
          msg.textContent = `완료 · ${fmt(s.seconds, 0)}초`;
          const idx = await (await fetch("cases.json", { cache: "no-store" })).json(); state.cases = idx.cases;
          const sel = $("#case-select"); sel.innerHTML = "";
          for (const c of state.cases) { const o = document.createElement("option"); o.value = c.case_id; o.textContent = optionText(c); sel.appendChild(o); }
          sel.value = j.case_id; await loadCase(j.case_id); setTimeout(() => (modal.hidden = true), 800); break;
        }
      }
    } catch (err) { msg.className = "small err"; msg.textContent = "오류: " + err.message; }
    $("#upload-submit").disabled = false;
  };
}

init().catch((e) => { console.error(e); $("#status-badge").textContent = "오류: " + e.message; });

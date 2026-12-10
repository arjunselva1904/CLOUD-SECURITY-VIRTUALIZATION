const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

async function api(path, data, method = "POST") {
  const res = await fetch(path, { method, headers: { "Content-Type": "application/json" },
    body: data ? JSON.stringify(data) : undefined });
  return res.json();
}

document.querySelectorAll(".tab").forEach(t => t.onclick = () => {
  document.querySelectorAll(".tab").forEach(x => x.classList.remove("active"));
  document.querySelectorAll(".panel").forEach(p => p.classList.remove("show"));
  t.classList.add("active"); $(t.dataset.tab).classList.add("show");
});

function badge(ok, text) { return `<span class="badge ${ok ? "ok" : "fail"}">${esc(text)}</span>`; }

function bar(label, used, total, unit) {
  const pct = Math.round(used / total * 100);
  const color = pct > 85 ? "var(--danger)" : pct > 60 ? "var(--warn)" : "var(--safe)";
  return `<div class="barlabel"><span>${label}</span><span>${used} / ${total} ${unit} (${pct}%)</span></div>
    <div class="bar"><div style="width:${pct}%;background:${color}"></div></div>`;
}

async function loadState() {
  const s = await api("/api/state", null, "GET");
  $("hostBars").innerHTML = bar("CPU", s.used.cpu, s.host.cpu, "cores")
    + bar("RAM", s.used.ram, s.host.ram, "GB") + bar("Disk", s.used.disk, s.host.disk, "GB");
  $("vmList").innerHTML = s.vms.length ? s.vms.map(v => `
    <div class="vm ${v.state === "running" ? "on" : ""}">
      <div class="top"><b>${esc(v.name)}${v.auto ? " (auto)" : ""}</b><span class="badge ${v.state}">${v.state}</span></div>
      <div class="spec">${esc(v.os)} · ${v.cpu} vCPU · ${v.ram} GB RAM · ${v.disk} GB disk</div>
      <div class="row">
        ${v.state === "running"
          ? `<button class="small ghost" onclick="vmAction(${v.id},'stop')">Stop</button>`
          : `<button class="small" onclick="vmAction(${v.id},'start')">Start</button>`}
        <button class="small danger" onclick="vmAction(${v.id},'delete')">Delete</button>
      </div>
    </div>`).join("") : '<p class="hint">No virtual machines yet. Create one above.</p>';
  $("logList").innerHTML = s.logs.length
    ? s.logs.map(l => `<li class="${l.level}"><b>${l.time}</b> ${esc(l.event)}</li>`).join("")
    : '<li class="empty">No events yet.</li>';
}

async function createVm() {
  const r = await api("/api/vms", {
    name: $("vmName").value, os: $("vmOs").value,
    cpu: $("vmCpu").value, ram: $("vmRam").value, disk: $("vmDisk").value });
  $("vmResult").innerHTML = badge(r.ok, r.message);
  if (r.ok) $("vmName").value = "";
  loadState();
}

async function vmAction(id, action) {
  const r = await api(`/api/vms/${id}/${action}`);
  $("vmResult").innerHTML = badge(r.ok, r.message);
  loadState();
}

async function runLb() {
  const r = await api("/api/loadbalance", { requests: $("lbReq").value, algorithm: $("lbAlgo").value });
  if (!r.ok) { $("lbResult").innerHTML = badge(false, r.message); return loadState(); }
  $("lbResult").innerHTML = `<b>${r.total} requests distributed</b>` + r.result.map(v => `
    <div class="barlabel"><span>${esc(v.name)} (${v.cpu} vCPU)</span><span>${v.requests} requests</span></div>
    <div class="bar"><div style="width:${v.requests / r.total * 100}%;background:var(--accent)"></div></div>`).join("");
  loadState();
}

async function runScale() {
  const r = await api("/api/autoscale", { load: $("loadRange").value });
  $("scaleResult").innerHTML = badge(r.ok, r.message);
  loadState();
}

async function runCost() {
  const r = await api("/api/cost", { cpu: $("cCpu").value, ram: $("cRam").value,
    disk: $("cDisk").value, hours: $("cHours").value });
  if (!r.ok) { $("costResult").innerHTML = badge(false, r.message); return; }
  $("costResult").innerHTML = `
    <div class="hint">Cost for this VM</div><div class="big">₹ ${r.total}</div>
    <div class="hint">₹ ${r.per_hour} per hour while running</div><br>
    <div class="hint">Your running VMs, if left on for a full month (730 h)</div>
    <div class="big">₹ ${r.fleet_month}</div>`;
  loadState();
}

async function clearLogs() { await api("/api/logs", null, "DELETE"); loadState(); }

loadState();

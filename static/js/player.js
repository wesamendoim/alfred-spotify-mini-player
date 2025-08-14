let playlist = [];
let index = -1;

const el = (id) => document.getElementById(id);
const audio = el("audio");
const cover = el("cover");
const trackTitle = el("trackTitle");
const trackArtist = el("trackArtist");
const trackAttrib = el("trackAttrib");
const licenseLink = el("licenseLink");
const trackTable = el("trackTable");
const emptyState = el("emptyState");

function fmtTime(sec) {
  if (!sec || isNaN(sec)) return "—";
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

function renderTable() {
  trackTable.innerHTML = "";
  if (!playlist.length) {
    emptyState.classList.remove("hidden");
    return;
  }
  emptyState.classList.add("hidden");

  playlist.forEach((t, i) => {
    const tr = document.createElement("tr");
    tr.className = "hover:bg-slate-50 cursor-pointer";
    tr.innerHTML = `
      <td class="p-3">${t.title}</td>
      <td class="p-3">${t.artist || "—"}</td>
      <td class="p-3">${t.album || "—"}</td>
      <td class="p-3">${t.genre || "—"}</td>
      <td class="p-3 text-right">${fmtTime(t.duration_sec)}</td>
    `;
    tr.addEventListener("click", () => playAt(i));
    trackTable.appendChild(tr);
  });
}

function showTrack(t) {
  cover.src = t.cover_url || "";
  trackTitle.textContent = t.title || "—";
  trackArtist.textContent = t.artist || "—";
  if (t.license_name && t.license_url) {
    licenseLink.textContent = t.license_name;
    licenseLink.href = t.license_url;
  } else {
    licenseLink.textContent = "";
    licenseLink.href = "#";
  }
  if (t.attribution) {
    trackAttrib.textContent = t.attribution;
    if (t.license_name && t.license_url) {
      // mantém o link da licença ao lado
      const a = document.createElement("a");
      a.href = t.license_url;
      a.target = "_blank";
      a.className = "underline";
      a.textContent = ` (${t.license_name})`;
      trackAttrib.appendChild(a);
    }
  } else {
    trackAttrib.textContent = "";
  }
}

function playAt(i) {
  if (i < 0 || i >= playlist.length) return;
  index = i;
  const t = playlist[index];
  audio.src = t.audio;
  showTrack(t);
  audio.play().catch(() => {});
}

function next() {
  if (!playlist.length) return;
  const i = (index + 1) % playlist.length;
  playAt(i);
}
function prev() {
  if (!playlist.length) return;
  const i = (index - 1 + playlist.length) % playlist.length;
  playAt(i);
}

async function fetchTracks(q = "") {
  const url = q ? `/api/tracks?q=${encodeURIComponent(q)}` : "/api/tracks";
  const res = await fetch(url);
  const data = await res.json();
  playlist = data;
  renderTable();
  if (playlist.length && index === -1) {
    playAt(0);
  }
}

el("btnSearch").addEventListener("click", () => {
  const q = el("search").value.trim();
  fetchTracks(q);
});
el("btnClear").addEventListener("click", () => {
  el("search").value = "";
  fetchTracks("");
});
el("nextBtn").addEventListener("click", next);
el("prevBtn").addEventListener("click", prev);
el("playBtn").addEventListener("click", () => {
  if (audio.paused) audio.play().catch(() => {});
  else audio.pause();
});
audio.addEventListener("ended", next);

// Inicializa
fetchTracks();

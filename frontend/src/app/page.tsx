"use client";

import {
  Activity, AlertTriangle, CirclePlus, Disc3, Download, LoaderCircle, LogOut, Music2,
  Play, Radio, RefreshCw, Settings2, Sparkles, Trash2, Waves, X,
} from "lucide-react";
import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { Artist, ArtistPayload, BrowserState, Job, Track } from "@/lib/types";

const colors = ["violet", "amber", "cyan", "rose", "green"];
const blankArtist: ArtistPayload = {
  name: "", slug: "", style_prompt: "", generation_rules: "", bpm_min: 80, bpm_max: 100,
  instrumental: true, default_track_count: 5, storage_folder: "",
};
const statusLabels: Record<string, string> = {
  queued: "В очереди", generating: "Генерируется", ready: "Готово", downloading: "Скачивается",
  downloaded: "Скачано", error: "Ошибка", manual_action: "Нужно действие",
};

function Login({ onSuccess }: { onSuccess: (email: string) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const result = await api<{ email: string }>("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) });
      onSuccess(result.email);
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Не удалось войти"); }
    finally { setBusy(false); }
  }
  return <main className="login-screen"><section className="login-card">
    <div className="brand login-brand"><span className="brand-mark"><Waves size={19} /></span><span>Suno<span>streamer</span></span></div>
    <span className="kicker">OWNER ACCESS</span><h1>Вход в панель</h1><p>Управление генерациями и WAV-медиатекой</p>
    <form onSubmit={submit}><label>Email<input autoFocus type="email" value={email} onChange={event => setEmail(event.target.value)} required /></label><label>Пароль<input type="password" value={password} onChange={event => setPassword(event.target.value)} required /></label>{error && <div className="form-error">{error}</div>}<button className="primary-action" disabled={busy}>{busy ? <LoaderCircle className="spin" size={17} /> : <Waves size={17} />}Войти</button></form>
  </section></main>;
}

function ArtistDialog({ artist, onClose, onSaved, onDeleted }: { artist: Artist | null; onClose: () => void; onSaved: () => void; onDeleted: () => void }) {
  const [form, setForm] = useState<ArtistPayload>(artist ? {
    name: artist.name, slug: artist.slug, style_prompt: artist.style_prompt, generation_rules: artist.generation_rules,
    bpm_min: artist.bpm_min, bpm_max: artist.bpm_max, instrumental: artist.instrumental,
    default_track_count: artist.default_track_count, storage_folder: artist.storage_folder,
  } : blankArtist);
  const [error, setError] = useState(""); const [busy, setBusy] = useState(false);
  const set = <K extends keyof ArtistPayload>(key: K, value: ArtistPayload[K]) => setForm(current => ({ ...current, [key]: value }));
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      await api(artist ? `/api/artists/${artist.id}` : "/api/artists", { method: artist ? "PUT" : "POST", body: JSON.stringify({ ...form, storage_folder: form.storage_folder || form.slug }) });
      onSaved();
    } catch (reason) { setError(reason instanceof Error ? reason.message : "Не удалось сохранить"); }
    finally { setBusy(false); }
  }
  async function remove() {
    if (!artist || !window.confirm(`Удалить артиста «${artist.name}» и его записи?`)) return;
    try { await api(`/api/artists/${artist.id}`, { method: "DELETE" }); onDeleted(); } catch (reason) { setError(reason instanceof Error ? reason.message : "Ошибка удаления"); }
  }
  return <div className="modal-backdrop" onMouseDown={event => event.currentTarget === event.target && onClose()}><section className="modal-card">
    <div className="modal-title"><div><span className="kicker">ARTIST SETTINGS</span><h2>{artist ? "Настройки артиста" : "Новый артист"}</h2></div><button className="icon-button" onClick={onClose}><X size={18} /></button></div>
    <form className="artist-form" onSubmit={submit}>
      <div className="form-grid"><label>Название<input value={form.name} onChange={event => { set("name", event.target.value); if (!artist) set("slug", event.target.value.toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,"")); }} required /></label><label>Slug<input value={form.slug} pattern="[a-z0-9]+(?:-[a-z0-9]+)*" onChange={event => set("slug", event.target.value)} required /></label></div>
      <label>Style prompt<textarea rows={4} value={form.style_prompt} onChange={event => set("style_prompt", event.target.value)} required /></label>
      <label>Дополнительные правила<textarea rows={3} value={form.generation_rules} onChange={event => set("generation_rules", event.target.value)} /></label>
      <div className="form-grid triple"><label>Мин. BPM<input type="number" min="30" max="300" value={form.bpm_min ?? ""} onChange={event => set("bpm_min", event.target.value ? Number(event.target.value) : null)} /></label><label>Макс. BPM<input type="number" min="30" max="300" value={form.bpm_max ?? ""} onChange={event => set("bpm_max", event.target.value ? Number(event.target.value) : null)} /></label><label>Запусков Suno (×2 трека)<input type="number" min="1" max="50" value={form.default_track_count} onChange={event => set("default_track_count", Number(event.target.value))} /></label></div>
      <label>Папка хранения<input value={form.storage_folder} placeholder={form.slug || "artist-slug"} onChange={event => set("storage_folder", event.target.value)} /></label>
      <label className="toggle"><input type="checkbox" checked={form.instrumental} onChange={event => set("instrumental", event.target.checked)} /><span />Instrumental</label>
      {error && <div className="form-error">{error}</div>}
      <div className="modal-actions">{artist && <button type="button" className="danger-button" onClick={remove}><Trash2 size={15} />Удалить</button>}<button type="button" className="secondary-button" onClick={onClose}>Отмена</button><button className="primary-action" disabled={busy}>{busy && <LoaderCircle className="spin" size={15} />}Сохранить</button></div>
    </form>
  </section></div>;
}

export default function Home() {
  const [owner, setOwner] = useState<string | null | undefined>(undefined);
  const [artists, setArtists] = useState<Artist[]>([]); const [jobs, setJobs] = useState<Job[]>([]); const [tracks, setTracks] = useState<Track[]>([]);
  const [browser, setBrowser] = useState<BrowserState | null>(null); const [counts, setCounts] = useState<Record<string, number>>({});
  const [dialog, setDialog] = useState<Artist | "new" | null>(null); const [toast, setToast] = useState(""); const [busy, setBusy] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [artistData, jobData, trackData, browserResult] = await Promise.all([
        api<Artist[]>("/api/artists"), api<Job[]>("/api/jobs"), api<Track[]>("/api/tracks"), api<BrowserState>("/api/browser").catch(() => null),
      ]);
      setArtists(artistData); setJobs(jobData); setTracks(trackData); setBrowser(browserResult);
      setCounts(current => Object.fromEntries(artistData.map(item => [item.id, current[item.id] ?? item.default_track_count])));
    } catch (reason) { if (reason instanceof ApiError && reason.status === 401) setOwner(null); }
  }, []);

  useEffect(() => { api<{email:string}>("/api/auth/me").then(result => { setOwner(result.email); refresh(); }).catch(() => setOwner(null)); }, [refresh]);
  useEffect(() => { if (!owner) return; const timer = window.setInterval(refresh, 4000); return () => window.clearInterval(timer); }, [owner, refresh]);
  useEffect(() => { if (!toast) return; const timer = window.setTimeout(() => setToast(""), 3500); return () => window.clearTimeout(timer); }, [toast]);

  const activeJobs = jobs.filter(job => ["queued","generating","downloading"].includes(job.status));
  const todayTracks = useMemo(() => tracks.filter(track => new Date(track.created_at).toDateString() === new Date().toDateString()).length, [tracks]);
  async function generate(artist: Artist) {
    setBusy(artist.id); try { const runs = counts[artist.id] || artist.default_track_count; await api(`/api/artists/${artist.id}/generate`, { method: "POST", body: JSON.stringify({ count: runs }) }); setToast(`${artist.name}: ${runs} запусков, ожидается ${runs * 2} треков`); await refresh(); } catch (reason) { setToast(reason instanceof Error ? reason.message : "Ошибка"); } finally { setBusy(null); }
  }
  async function generateAll() { setBusy("all"); try { await api("/api/generate-all", { method:"POST" }); setToast("Все артисты добавлены в очередь"); await refresh(); } catch (reason) { setToast(reason instanceof Error ? reason.message : "Ошибка"); } finally { setBusy(null); } }
  async function retry(job: Job) { setBusy(job.id); try { await api(`/api/jobs/${job.id}/retry`, { method:"POST" }); setToast("Задача возвращена в очередь"); await refresh(); } catch (reason) { setToast(reason instanceof Error ? reason.message : "Ошибка"); } finally { setBusy(null); } }
  async function deleteTrack(track: Track) { if (!window.confirm(`Удалить ${track.file_name}?`)) return; await api(`/api/tracks/${track.id}`, { method:"DELETE" }); await refresh(); }
  async function logout() { await api("/api/auth/logout", { method:"POST" }); setOwner(null); }

  if (owner === undefined) return <main className="loading-screen"><Waves size={30} /><span>Загружаем студию…</span></main>;
  if (!owner) return <Login onSuccess={email => { setOwner(email); refresh(); }} />;
  const browserReady = browser?.status === "ready";

  return <main className="app-shell">
    <aside className="sidebar">
      <div className="brand"><span className="brand-mark"><Waves size={19} /></span><span>Suno<span>streamer</span></span></div>
      <nav><a className="nav-item active" href="#artists"><Disc3 size={18} />Артисты</a><a className="nav-item" href="#queue"><Activity size={18} />Очередь <span className="nav-count">{activeJobs.length}</span></a><a className="nav-item" href="#library"><Music2 size={18} />Медиатека</a></nav>
      <div className={`browser-card ${!browserReady ? "warning" : ""}`}><div className="eyebrow"><span className="status-dot" /> {browserReady ? "Браузер готов" : "Требуется внимание"}</div><p>{browser?.message ?? "Worker запускается…"}</p><a className="text-button" href={process.env.NEXT_PUBLIC_NOVNC_URL || "http://localhost:7900/vnc.html?autoconnect=true&resize=scale"} target="_blank">Открыть ручной вход</a></div>
    </aside>

    <section className="content">
      <header className="topbar"><div><div className="breadcrumb">WORKSPACE / <b>PRODUCTION</b></div><h1>Музыкальные проекты</h1></div><div className="owner"><span>{owner.slice(0,2).toUpperCase()}</span><div><b>Владелец</b><small>{owner}</small></div><button className="icon-button" onClick={logout} aria-label="Выйти"><LogOut size={15}/></button></div></header>
      <div className="stats-row"><div><small>АРТИСТОВ</small><strong>{String(artists.length).padStart(2,"0")}</strong><span>без ограничений</span></div><div><small>В ОЧЕРЕДИ</small><strong>{String(activeJobs.length).padStart(2,"0")}</strong><span className="accent-amber">последовательно</span></div><div><small>ГОТОВО СЕГОДНЯ</small><strong>{String(todayTracks).padStart(2,"0")}</strong><span className="accent-green">original WAV</span></div><div className="pulse-stat"><Radio size={18}/><span><small>SUNO WORKER</small><b>{browser?.message ?? "Подключение…"}</b></span></div></div>

      <section id="artists" className="section-block"><div className="section-heading"><div><span className="kicker">01 / PROJECTS</span><h2>Артисты</h2></div><button className="secondary-button" onClick={() => setDialog("new")}><CirclePlus size={17}/>Добавить артиста</button></div>
        {artists.length === 0 ? <div className="empty-state"><Disc3 size={28}/><b>Добавьте первый проект</b><span>Стиль, BPM и папка будут храниться отдельно.</span></div> : <div className="artist-grid">{artists.map((artist,index) => <article className={`artist-card ${colors[index%colors.length]}`} key={artist.id}><div className="card-top"><span className="project-index">{String(index+1).padStart(2,"0")}</span><button className="icon-button" onClick={() => setDialog(artist)} aria-label={`Настройки ${artist.name}`}><Settings2 size={18}/></button></div><div className="artwork"><div className="orb"/><div className="wave-lines"/></div><div className="artist-copy"><span>{artist.style_prompt.slice(0,42)}{artist.style_prompt.length>42?"…":""}</span><h3>{artist.name}</h3><p>{artist.instrumental?"Instrumental":"Vocals allowed"} · {artist.bpm_min ?? "—"}–{artist.bpm_max ?? "—"} BPM</p></div><div className="generator-row"><label>ЗАПУСКОВ<input value={counts[artist.id] ?? artist.default_track_count} type="number" min="1" max="50" onChange={event => setCounts(current => ({...current,[artist.id]:Number(event.target.value)}))}/></label><button className="generate-button" disabled={busy===artist.id} onClick={() => generate(artist)}>{busy===artist.id?<LoaderCircle className="spin" size={16}/>:<Sparkles size={16}/>}Сгенерировать</button></div></article>)}</div>}
        <button className="generate-all" disabled={!artists.length || busy==="all"} onClick={generateAll}><span>{busy==="all"?<LoaderCircle className="spin" size={19}/>:<Sparkles size={19}/>}Сгенерировать всё</span><small>{artists.reduce((sum,item)=>sum+item.default_track_count,0)} запусков · {artists.reduce((sum,item)=>sum+item.default_track_count*2,0)} треков</small></button>
      </section>

      <section id="queue" className="queue-preview"><div className="section-heading"><div><span className="kicker">02 / LIVE QUEUE</span><h2>Последние задачи</h2></div><button className="text-button" onClick={refresh}><RefreshCw size={12}/> Обновить</button></div>
        {jobs.length===0?<div className="empty-inline">Очередь пока пуста</div>:jobs.slice(0,8).map((job,index)=>{const percent=Math.round(job.completed_tracks/Math.max(job.requested_tracks,1)*100);const problem=["error","manual_action"].includes(job.status);const screenshot=job.screenshot_path?.split(/[\\/]/).pop();return <div className={`queue-row ${job.status==="queued"?"muted":""} ${problem?"problem":""}`} key={job.id}><span className={problem?"problem-icon":job.status==="generating"?"playing":"queue-number"}>{problem?<AlertTriangle size={15}/>:job.status==="generating"?<span/>:String(index+1).padStart(2,"0")}</span><div><b>{job.artist_name}</b><small>{statusLabels[job.status]??job.status} · {job.completed_tracks} из {job.requested_tracks}{job.error_message?` · ${job.error_message}`:""}{screenshot&&<> · <a href={`/api/screenshots/${screenshot}`} target="_blank">скриншот</a></>}</small></div><div className="progress"><span style={{width:`${Math.max(percent,job.status==="queued"?4:0)}%`}}/></div><strong>{problem?<button className="retry-button" disabled={busy===job.id} onClick={()=>retry(job)}><RefreshCw size={12}/>Повторить</button>:job.status==="downloaded"?"100%":`${percent}%`}</strong></div>})}
      </section>

      <section id="library" className="library"><div className="section-heading"><div><span className="kicker">03 / WAV LIBRARY</span><h2>Готовые треки</h2></div><span className="library-count">{tracks.length} файлов</span></div>
        {tracks.length===0?<div className="empty-state"><Music2 size={28}/><b>Медиатека пока пуста</b><span>Готовые original WAV появятся здесь автоматически.</span></div>:<div className="track-list">{tracks.map((track,index)=><article className="track-item" key={track.id}><span className="track-index">{String(index+1).padStart(2,"0")}</span><span className="play-icon"><Play size={13} fill="currentColor"/></span><div className="track-meta"><b>{track.title}</b><small>{track.artist_name} · {(track.file_size/1024/1024).toFixed(1)} MB · {new Date(track.created_at).toLocaleDateString("ru-RU")}</small></div><audio controls preload="none" src={`/api/tracks/${track.id}/audio`}/><a className="icon-button" href={`/api/tracks/${track.id}/audio?download=true`} aria-label="Скачать WAV"><Download size={15}/></a><button className="icon-button danger" onClick={()=>deleteTrack(track)} aria-label="Удалить"><Trash2 size={15}/></button></article>)}</div>}
      </section>
    </section>
    {dialog && <ArtistDialog artist={dialog==="new"?null:dialog} onClose={()=>setDialog(null)} onSaved={()=>{setDialog(null);setToast("Настройки сохранены");refresh();}} onDeleted={()=>{setDialog(null);setToast("Артист удалён");refresh();}}/>}
    {toast && <div className="toast">{toast}</div>}
  </main>;
}

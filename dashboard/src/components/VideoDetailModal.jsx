import React, { useState, useEffect } from 'react';
import {
  X,
  Save,
  Trash2,
  Upload,
  Clock,
  CheckCircle2,
  AlertCircle,
  ExternalLink,
  Image as ImageIcon,
  Mic,
  FileText,
  Youtube,
  Send,
  Calendar,
} from 'lucide-react';

const DEFAULT_CATEGORIES = [
  { id: '20', label: '20 — Игры (Gaming)' },
  { id: '22', label: '22 — Люди и блоги' },
  { id: '24', label: '24 — Развлечения' },
  { id: '27', label: '27 — Образование' },
  { id: '28', label: '28 — Наука и техника' },
  { id: '1', label: '1 — Фильмы и анимация' },
  { id: '10', label: '10 — Музыка' },
];

function toLocalDatetimeInputValue(date) {
  const pad = (n) => String(n).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(
    date.getHours()
  )}:${pad(date.getMinutes())}`;
}

function defaultScheduleDate() {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  d.setHours(18, 0, 0, 0);
  return toLocalDatetimeInputValue(d);
}

export default function VideoDetailModal({
  video,
  channels,
  ytStatus,
  onUpdated,
  onDeleted,
  onClose,
}) {
  const [title, setTitle] = useState(video.title || '');
  const [description, setDescription] = useState(video.description || '');
  const [tags, setTags] = useState(video.tags || 'shorts');
  const [categoryId, setCategoryId] = useState(String(video.categoryId || '24'));
  const [privacyStatus, setPrivacyStatus] = useState(video.privacyStatus || 'public');
  const [channelId, setChannelId] = useState(video.channelId || '');
  const [script, setScript] = useState(video.script || '');
  const [notes, setNotes] = useState(video.notes || '');
  const [activeTab, setActiveTab] = useState('publish'); // 'publish' | 'meta' | 'script'

  // Выбор YouTube-аккаунтов (привязка канала имеет приоритет)
  const linkedChannel = channels.find((c) => c.id === channelId);
  const initialAcc =
    linkedChannel?.youtubeAccountId ||
    video.accountId ||
    '';
  const [selectedAccounts, setSelectedAccounts] = useState(initialAcc ? [initialAcc] : []);

  useEffect(() => {
    if (linkedChannel?.youtubeAccountId && selectedAccounts.length === 0) {
      setSelectedAccounts([linkedChannel.youtubeAccountId]);
    }
  }, [linkedChannel?.youtubeAccountId]);

  // Дата отложенной публикации
  const [scheduleInput, setScheduleInput] = useState(
    video.publishAt ? toLocalDatetimeInputValue(new Date(video.publishAt)) : defaultScheduleDate()
  );
  const [madeForKids, setMadeForKids] = useState(false);

  const [saving, setSaving] = useState(false);
  const [saveMsg, setSaveMsg] = useState('');
  const [uploading, setUploading] = useState(false);
  const [uploadState, setUploadState] = useState(null); // { status, progress, tasks, error, isScheduled }

  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  // Автообновление выбранного YouTube-аккаунта при смене канала
  const handleChannelChange = (newChId) => {
    setChannelId(newChId);
    const ch = channels.find((c) => c.id === newChId);
    if (ch) {
      if (ch.youtubeAccountId) setSelectedAccounts([ch.youtubeAccountId]);
      if (ch.defaultCategoryId) setCategoryId(ch.defaultCategoryId);
      if (ch.defaultPrivacy) setPrivacyStatus(ch.defaultPrivacy);
    }
  };

  const toggleAccount = (accId) => {
    setSelectedAccounts((prev) =>
      prev.includes(accId) ? prev.filter((id) => id !== accId) : [...prev, accId]
    );
  };

  const applyPreset = (type) => {
    if (type === '+1d12') {
      const parsed = scheduleInput ? new Date(scheduleInput) : new Date();
      const target = Number.isNaN(parsed.getTime()) ? new Date() : parsed;
      target.setDate(target.getDate() + 1);
      target.setHours(12, 0, 0, 0);
      setScheduleInput(toLocalDatetimeInputValue(target));
      return;
    }
    const d = new Date();
    if (type === '+2h') {
      d.setHours(d.getHours() + 2, 0, 0, 0);
    } else if (type === 'tomorrow12') {
      d.setDate(d.getDate() + 1);
      d.setHours(12, 0, 0, 0);
    } else if (type === 'tomorrow18') {
      d.setDate(d.getDate() + 1);
      d.setHours(18, 0, 0, 0);
    } else if (type === '+2d18') {
      d.setDate(d.getDate() + 2);
      d.setHours(18, 0, 0, 0);
    }
    setScheduleInput(toLocalDatetimeInputValue(d));
  };

  const handleSaveMeta = async () => {
    setSaving(true);
    setSaveMsg('');
    try {
      const resp = await fetch(`/api/videos/${encodeURIComponent(video.id)}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          title,
          description,
          tags,
          categoryId,
          privacyStatus,
          channelId,
          accountId: selectedAccounts[0] || '',
          script,
          notes,
        }),
      });
      const updated = await resp.json();
      if (!resp.ok) throw new Error(updated.error || 'Ошибка сохранения');
      setSaveMsg('Сохранено');
      setTimeout(() => setSaveMsg(''), 2000);
      onUpdated();
    } catch (err) {
      alert(err.message);
    } finally {
      setSaving(false);
    }
  };

  const handleThumbUpload = async (file) => {
    if (!file) return;
    const fd = new FormData();
    fd.append('thumbnail_file', file);
    const resp = await fetch(`/api/videos/${encodeURIComponent(video.id)}/thumbnail`, {
      method: 'POST',
      body: fd,
    });
    if (resp.ok) {
      onUpdated();
    }
  };

  const handleDelete = async () => {
    if (!window.confirm(`Удалить ролик «${video.title}» и все его файлы?`)) return;
    const resp = await fetch(`/api/videos/${encodeURIComponent(video.id)}`, {
      method: 'DELETE',
    });
    if (resp.ok) {
      onDeleted(video.id);
      onClose();
    }
  };

  const handlePublish = async (scheduled) => {
    if (!ytStatus.online) {
      setUploadState({
        status: 'failed',
        error: 'YouTube Uploader API не запущен на http://localhost:8000',
      });
      return;
    }
    if (!video.hasVideo) {
      setUploadState({ status: 'failed', error: 'У ролика отсутствует видеофайл' });
      return;
    }
    if (selectedAccounts.length === 0) {
      setUploadState({
        status: 'failed',
        error: 'Выберите хотя бы один YouTube-канал для выгрузки',
      });
      return;
    }

    let publishAtIso = null;
    if (scheduled) {
      const parsed = new Date(scheduleInput);
      if (Number.isNaN(parsed.getTime()) || parsed.getTime() <= Date.now()) {
        setUploadState({
          status: 'failed',
          error: 'Укажите дату и время публикации в будущем',
        });
        return;
      }
      publishAtIso = parsed.toISOString();
    }

    setUploading(true);
    setUploadState({
      status: 'starting',
      progress: 5,
      isScheduled: scheduled,
      publishAt: publishAtIso,
      tasks: [],
    });

    try {
      const resp = await fetch('/api/youtube/upload', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          videoId: video.id,
          accountIds: selectedAccounts,
          title,
          description,
          tags,
          categoryId,
          privacyStatus,
          publishAt: publishAtIso,
          madeForKids,
        }),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || 'Ошибка запуска выгрузки');

      const batchId = data.batchId;
      setUploadState({
        status: 'uploading',
        progress: 15,
        isScheduled: scheduled,
        publishAt: publishAtIso,
        tasks: data.tasks || [],
      });

      const poll = setInterval(async () => {
        try {
          const stResp = await fetch(`/api/youtube/batch/${encodeURIComponent(batchId)}`);
          if (!stResp.ok) return;
          const st = await stResp.json();
          const tasks = st.tasks || [];
          const avgProgress =
            tasks.length > 0
              ? Math.round(tasks.reduce((acc, t) => acc + (t.progress || 0), 0) / tasks.length)
              : 50;

          if (st.all_completed) {
            clearInterval(poll);
            setUploading(false);
            const anyFailed = tasks.some((t) => t.status === 'failed');
            setUploadState({
              status: anyFailed ? 'failed' : 'completed',
              progress: 100,
              isScheduled: scheduled,
              publishAt: publishAtIso,
              tasks,
              error: anyFailed
                ? tasks.find((t) => t.status === 'failed')?.error || 'Часть загрузок завершилась ошибкой'
                : null,
            });
            onUpdated();
          } else {
            setUploadState({
              status: 'uploading',
              progress: Math.max(15, avgProgress),
              isScheduled: scheduled,
              publishAt: publishAtIso,
              tasks,
            });
          }
        } catch {
          // ignore transient polling error
        }
      }, 1500);
    } catch (err) {
      setUploading(false);
      setUploadState({ status: 'failed', error: err.message });
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="bg-[#0f0f12] border border-zinc-800 rounded-3xl w-full max-w-5xl h-[90vh] flex flex-col shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Top Bar */}
        <div className="px-6 py-4 border-b border-zinc-800/80 flex items-center justify-between gap-4 bg-[#0c0c0f]">
          <div className="min-w-0">
            <h2 className="text-sm font-bold text-zinc-100 truncate">{title || video.id}</h2>
            <p className="text-[11px] text-zinc-500 font-mono truncate">
              videos/{video.id}
              {video.durationSec ? ` • ${video.durationSec}s` : ''}
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {saveMsg && <span className="text-xs text-emerald-400 font-medium">{saveMsg}</span>}
            <button
              type="button"
              onClick={handleSaveMeta}
              disabled={saving}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium bg-zinc-800 hover:bg-zinc-700 text-zinc-200 cursor-pointer"
            >
              <Save className="w-3.5 h-3.5" />
              <span>{saving ? 'Сохранение...' : 'Сохранить'}</span>
            </button>
            <button
              type="button"
              onClick={handleDelete}
              title="Удалить ролик"
              className="p-2 rounded-lg bg-zinc-900 hover:bg-red-500/20 text-zinc-400 hover:text-red-400 border border-zinc-800 cursor-pointer"
            >
              <Trash2 className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={onClose}
              className="w-8 h-8 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-400 hover:text-white flex items-center justify-center cursor-pointer"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Body Split */}
        <div className="flex-1 flex flex-col md:flex-row min-h-0 overflow-hidden">
          {/* Left: Video Player & Assets */}
          <div className="w-full md:w-[320px] shrink-0 bg-[#09090b] border-b md:border-b-0 md:border-r border-zinc-800/80 p-5 flex flex-col gap-4 overflow-y-auto">
            <div className="aspect-[9/16] w-full max-w-[260px] mx-auto bg-black rounded-2xl overflow-hidden border border-zinc-800 shadow-lg">
              {video.videoUrl ? (
                <video
                  src={video.videoUrl}
                  poster={video.thumbnailUrl || undefined}
                  controls
                  playsInline
                  className="w-full h-full object-contain bg-black"
                />
              ) : (
                <div className="w-full h-full flex items-center justify-center text-xs text-zinc-600">
                  Видеофайл не найден
                </div>
              )}
            </div>

            {/* Thumbnail Replace */}
            <div className="flex items-center justify-between gap-2 bg-zinc-900/70 border border-zinc-800 rounded-xl p-2.5">
              <div className="flex items-center gap-2 min-w-0">
                <ImageIcon className="w-4 h-4 text-zinc-400 shrink-0" />
                <span className="text-xs text-zinc-300 truncate">
                  {video.hasThumbnail ? 'Обложка загружена' : 'Нет обложки'}
                </span>
              </div>
              <label className="text-[11px] font-medium text-rose-400 hover:text-rose-300 cursor-pointer shrink-0">
                Заменить
                <input
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={(e) => handleThumbUpload(e.target.files?.[0])}
                />
              </label>
            </div>

            {/* Voiceover Player if available */}
            {video.voiceUrl && (
              <div className="bg-zinc-900/70 border border-zinc-800 rounded-xl p-3 space-y-2">
                <div className="flex items-center gap-1.5 text-xs font-medium text-zinc-300">
                  <Mic className="w-3.5 h-3.5 text-rose-400" />
                  <span>Озвучка</span>
                </div>
                <audio src={video.voiceUrl} controls className="w-full h-8" />
              </div>
            )}

            {/* Existing YouTube link */}
            {video.youtubeUrl && (
              <a
                href={video.youtubeUrl}
                target="_blank"
                rel="noreferrer"
                className="flex items-center justify-center gap-2 py-2.5 px-3 rounded-xl bg-sky-500/15 border border-sky-500/30 text-sky-300 hover:bg-sky-500/25 text-xs font-semibold transition-colors"
              >
                <Youtube className="w-4 h-4" />
                <span>Открыть видео на YouTube</span>
                <ExternalLink className="w-3.5 h-3.5" />
              </a>
            )}
          </div>

          {/* Right: Tabs (Publish / Meta / Script) */}
          <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
            <div className="px-6 py-3 border-b border-zinc-800/80 flex items-center gap-2 bg-[#0b0b0e]">
              {[
                { id: 'publish', label: 'Выгрузка и расписание', icon: Upload },
                { id: 'meta', label: 'Метаданные YouTube', icon: FileText },
                { id: 'script', label: 'Сценарий и заметки', icon: Mic },
              ].map((t) => {
                const Icon = t.icon;
                return (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setActiveTab(t.id)}
                    className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer ${
                      activeTab === t.id
                        ? 'bg-zinc-800 text-white'
                        : 'text-zinc-400 hover:text-zinc-200 hover:bg-zinc-900'
                    }`}
                  >
                    <Icon className="w-3.5 h-3.5" />
                    <span>{t.label}</span>
                  </button>
                );
              })}
            </div>

            <div className="flex-1 overflow-y-auto p-6 space-y-5">
              {activeTab === 'publish' && (
                <>
                  {/* Select YouTube Accounts */}
                  <div className="space-y-2.5">
                    <div className="flex items-center justify-between">
                      <label className="text-xs font-semibold text-zinc-200 flex items-center gap-1.5">
                        <Youtube className="w-4 h-4 text-red-500" />
                        Куда выгружать (аккаунты из youtube-uploader)
                      </label>
                      <a
                        href={ytStatus.apiUrl || 'http://localhost:8000'}
                        target="_blank"
                        rel="noreferrer"
                        className="text-[11px] text-zinc-400 hover:text-white flex items-center gap-1"
                      >
                        <span>Управление OAuth</span>
                        <ExternalLink className="w-3 h-3" />
                      </a>
                    </div>

                    {!ytStatus.online ? (
                      <div className="p-4 rounded-xl bg-amber-500/10 border border-amber-500/25 text-xs text-amber-300">
                        YouTube Uploader API не отвечает на{' '}
                        <code className="font-mono">http://localhost:8000</code>. Запустите его
                        через <code className="font-mono">./scripts/start_all.sh</code>.
                      </div>
                    ) : ytStatus.accounts.length === 0 ? (
                      <div className="p-4 rounded-xl bg-zinc-900 border border-zinc-800 text-xs text-zinc-400">
                        В youtube-uploader пока нет подключенных аккаунтов. Откройте{' '}
                        <a
                          href="http://localhost:8000"
                          target="_blank"
                          rel="noreferrer"
                          className="text-rose-400 underline"
                        >
                          http://localhost:8000
                        </a>{' '}
                        и подключите YouTube-канал.
                      </div>
                    ) : (
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        {ytStatus.accounts.map((acc) => {
                          const checked = selectedAccounts.includes(acc.account_id);
                          return (
                            <button
                              key={acc.account_id}
                              type="button"
                              onClick={() => toggleAccount(acc.account_id)}
                              className={`flex items-center gap-3 p-2.5 rounded-xl border text-left transition-all cursor-pointer ${
                                checked
                                  ? 'bg-rose-500/10 border-rose-500/50 text-white'
                                  : 'bg-zinc-900/70 border-zinc-800 text-zinc-300 hover:border-zinc-700'
                              }`}
                            >
                              {acc.avatar_url ? (
                                <img
                                  src={acc.avatar_url}
                                  alt={acc.title}
                                  className="w-8 h-8 rounded-full object-cover shrink-0"
                                />
                              ) : (
                                <div className="w-8 h-8 rounded-full bg-zinc-800 flex items-center justify-center text-xs font-bold shrink-0">
                                  {acc.title?.[0] || 'Y'}
                                </div>
                              )}
                              <div className="min-w-0 flex-1">
                                <div className="text-xs font-semibold truncate">{acc.title}</div>
                                <div className="text-[10px] text-zinc-500 truncate">
                                  {acc.custom_url || acc.account_id}
                                </div>
                              </div>
                              <div
                                className={`w-4 h-4 rounded-full border flex items-center justify-center shrink-0 ${
                                  checked
                                    ? 'bg-rose-500 border-rose-500'
                                    : 'border-zinc-600'
                                }`}
                              >
                                {checked && <CheckCircle2 className="w-3 h-3 text-white" />}
                              </div>
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </div>

                  {/* Quick Title & Privacy check */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block text-xs font-medium text-zinc-400 mb-1">
                        Заголовок на YouTube
                      </label>
                      <input
                        type="text"
                        value={title}
                        onChange={(e) => setTitle(e.target.value)}
                        className="w-full bg-zinc-900 border border-zinc-800 rounded-xl px-3 py-2 text-xs text-zinc-100 focus:outline-none focus:border-zinc-600"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-zinc-400 mb-1">
                        Доступ при моментальной выгрузке
                      </label>
                      <select
                        value={privacyStatus}
                        onChange={(e) => setPrivacyStatus(e.target.value)}
                        className="w-full bg-zinc-900 border border-zinc-800 rounded-xl px-3 py-2 text-xs text-zinc-100 focus:outline-none focus:border-zinc-600"
                      >
                        <option value="public">Открытый (Public)</option>
                        <option value="unlisted">По ссылке (Unlisted)</option>
                        <option value="private">Приватный (Private)</option>
                      </select>
                    </div>
                  </div>

                  {/* Action Cards: Publish Now vs Schedule */}
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                    {/* Immediate */}
                    <div className="rounded-2xl bg-zinc-900/70 border border-zinc-800 p-4 flex flex-col justify-between gap-4">
                      <div>
                        <div className="flex items-center gap-2 text-xs font-bold text-zinc-100 mb-1">
                          <Send className="w-4 h-4 text-emerald-400" />
                          <span>Выгрузить сейчас</span>
                        </div>
                        <p className="text-[11px] text-zinc-400 leading-relaxed">
                          Ролик сразу уйдёт на выбранные YouTube-каналы со статусом{' '}
                          <span className="text-zinc-200 font-medium">{privacyStatus}</span>.
                        </p>
                      </div>
                      <button
                        type="button"
                        disabled={uploading || !ytStatus.online}
                        onClick={() => handlePublish(false)}
                        className="w-full py-2.5 px-4 rounded-xl text-xs font-semibold text-white bg-emerald-600 hover:bg-emerald-500 disabled:opacity-40 active:scale-[0.98] transition-all cursor-pointer flex items-center justify-center gap-2"
                      >
                        <Upload className="w-4 h-4" />
                        <span>{uploading ? 'Выгрузка...' : 'Опубликовать сейчас'}</span>
                      </button>
                    </div>

                    {/* Scheduled */}
                    <div className="rounded-2xl bg-zinc-900/70 border border-zinc-800 p-4 flex flex-col justify-between gap-3">
                      <div className="space-y-2.5">
                        <div className="flex items-center gap-2 text-xs font-bold text-zinc-100">
                          <Calendar className="w-4 h-4 text-amber-400" />
                          <span>Отложить публикацию</span>
                        </div>
                        <input
                          type="datetime-local"
                          value={scheduleInput}
                          onChange={(e) => setScheduleInput(e.target.value)}
                          className="w-full bg-zinc-950 border border-zinc-700 rounded-xl px-3 py-2 text-xs text-zinc-100 focus:outline-none focus:border-amber-500"
                        />
                        <div className="flex flex-wrap gap-1.5">
                          {[
                            { id: '+2h', label: '+2 часа' },
                            { id: 'tomorrow12', label: 'Завтра 12:00' },
                            { id: 'tomorrow18', label: 'Завтра 18:00' },
                            { id: '+2d18', label: '+2 дня 18:00' },
                            { id: '+1d12', label: '+1 день 12:00' },
                          ].map((p) => (
                            <button
                              key={p.id}
                              type="button"
                              onClick={() => applyPreset(p.id)}
                              className="text-[10px] px-2 py-1 rounded-md bg-zinc-800 hover:bg-zinc-700 text-zinc-300 cursor-pointer"
                            >
                              {p.label}
                            </button>
                          ))}
                        </div>
                      </div>
                      <button
                        type="button"
                        disabled={uploading || !ytStatus.online}
                        onClick={() => handlePublish(true)}
                        className="w-full py-2.5 px-4 rounded-xl text-xs font-semibold text-zinc-950 bg-amber-400 hover:bg-amber-300 disabled:opacity-40 active:scale-[0.98] transition-all cursor-pointer flex items-center justify-center gap-2"
                      >
                        <Clock className="w-4 h-4" />
                        <span>{uploading ? 'Отправка...' : 'Запланировать на YouTube'}</span>
                      </button>
                    </div>
                  </div>

                  {/* Upload Progress / Result */}
                  {uploadState && (
                    <div
                      className={`rounded-2xl p-4 border space-y-2.5 ${
                        uploadState.status === 'failed'
                          ? 'bg-red-500/10 border-red-500/30'
                          : uploadState.status === 'completed'
                          ? 'bg-emerald-500/10 border-emerald-500/30'
                          : 'bg-zinc-900 border-zinc-700'
                      }`}
                    >
                      <div className="flex items-center justify-between text-xs font-semibold">
                        <span className="flex items-center gap-2">
                          {uploadState.status === 'failed' ? (
                            <AlertCircle className="w-4 h-4 text-red-400" />
                          ) : uploadState.status === 'completed' ? (
                            <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                          ) : (
                            <Upload className="w-4 h-4 text-sky-400 animate-bounce" />
                          )}
                          <span>
                            {uploadState.status === 'failed'
                              ? 'Ошибка выгрузки'
                              : uploadState.status === 'completed'
                              ? uploadState.isScheduled
                                ? 'Успешно запланировано на YouTube!'
                                : 'Успешно опубликовано на YouTube!'
                              : 'Идёт загрузка на YouTube...'}
                          </span>
                        </span>
                        {uploadState.progress != null && uploadState.status !== 'failed' && (
                          <span className="font-mono tabular-nums">{uploadState.progress}%</span>
                        )}
                      </div>

                      {uploadState.status !== 'failed' && (
                        <div className="w-full h-1.5 bg-zinc-800 rounded-full overflow-hidden">
                          <div
                            className={`h-full transition-all duration-300 ${
                              uploadState.status === 'completed' ? 'bg-emerald-400' : 'bg-sky-400'
                            }`}
                            style={{ width: `${uploadState.progress || 0}%` }}
                          />
                        </div>
                      )}

                      {uploadState.error && (
                        <p className="text-xs text-red-300">{uploadState.error}</p>
                      )}

                      {uploadState.tasks?.length > 0 && (
                        <div className="space-y-1.5 pt-1">
                          {uploadState.tasks.map((t, i) => (
                            <div
                              key={t.task_id || i}
                              className="flex items-center justify-between text-[11px] bg-black/30 rounded-lg px-3 py-1.5"
                            >
                              <span className="text-zinc-200 font-medium truncate">
                                {t.channel_title || t.account_id}
                              </span>
                              <div className="flex items-center gap-2 shrink-0">
                                <span className="text-zinc-400 font-mono tabular-nums">
                                  {Math.round(t.progress || 0)}% • {t.status}
                                </span>
                                {(t.url || t.video_id) && (
                                  <a
                                    href={t.url || `https://www.youtube.com/watch?v=${t.video_id}`}
                                    target="_blank"
                                    rel="noreferrer"
                                    className="text-sky-400 hover:text-sky-300 inline-flex items-center gap-1 font-medium"
                                  >
                                    <span>Смотреть</span>
                                    <ExternalLink className="w-3 h-3" />
                                  </a>
                                )}
                              </div>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </>
              )}

              {activeTab === 'meta' && (
                <div className="space-y-4">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    <div>
                      <label className="block text-xs font-medium text-zinc-400 mb-1.5">
                        Канал студии
                      </label>
                      <select
                        value={channelId}
                        onChange={(e) => handleChannelChange(e.target.value)}
                        className="w-full bg-zinc-900 border border-zinc-800 rounded-xl px-3.5 py-2 text-xs text-zinc-100 focus:outline-none focus:border-zinc-600"
                      >
                        <option value="">Без канала</option>
                        {channels.map((c) => (
                          <option key={c.id} value={c.id}>
                            {c.name}
                          </option>
                        ))}
                      </select>
                    </div>

                    <div>
                      <label className="block text-xs font-medium text-zinc-400 mb-1.5">
                        Категория YouTube
                      </label>
                      <select
                        value={categoryId}
                        onChange={(e) => setCategoryId(e.target.value)}
                        className="w-full bg-zinc-900 border border-zinc-800 rounded-xl px-3.5 py-2 text-xs text-zinc-100 focus:outline-none focus:border-zinc-600"
                      >
                        {DEFAULT_CATEGORIES.map((c) => (
                          <option key={c.id} value={c.id}>
                            {c.label}
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>

                  <div>
                    <label className="block text-xs font-medium text-zinc-400 mb-1.5">
                      Заголовок видео
                    </label>
                    <input
                      type="text"
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                      className="w-full bg-zinc-900 border border-zinc-800 rounded-xl px-3.5 py-2 text-sm text-zinc-100 focus:outline-none focus:border-zinc-600"
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-medium text-zinc-400 mb-1.5">
                      Описание видео
                    </label>
                    <textarea
                      rows={5}
                      value={description}
                      onChange={(e) => setDescription(e.target.value)}
                      className="w-full bg-zinc-900 border border-zinc-800 rounded-xl px-3.5 py-2.5 text-xs text-zinc-100 focus:outline-none focus:border-zinc-600"
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-medium text-zinc-400 mb-1.5">
                      Теги (через запятую)
                    </label>
                    <input
                      type="text"
                      value={tags}
                      onChange={(e) => setTags(e.target.value)}
                      className="w-full bg-zinc-900 border border-zinc-800 rounded-xl px-3.5 py-2 text-xs text-zinc-100 focus:outline-none focus:border-zinc-600"
                    />
                  </div>

                  <label className="flex items-center gap-2 text-xs text-zinc-300 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={madeForKids}
                      onChange={(e) => setMadeForKids(e.target.checked)}
                      className="rounded border-zinc-700 bg-zinc-900"
                    />
                    <span>Видео специально для детей (COPPA)</span>
                  </label>
                </div>
              )}

              {activeTab === 'script' && (
                <div className="space-y-4">
                  <div>
                    <label className="block text-xs font-medium text-zinc-400 mb-1.5">
                      Текст сценария / озвучки
                    </label>
                    <textarea
                      rows={10}
                      value={script}
                      onChange={(e) => setScript(e.target.value)}
                      placeholder="Сценарий ролика..."
                      className="w-full bg-zinc-900 border border-zinc-800 rounded-xl px-3.5 py-2.5 text-xs text-zinc-100 font-mono leading-relaxed focus:outline-none focus:border-zinc-600"
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-medium text-zinc-400 mb-1.5">
                      Заметки
                    </label>
                    <textarea
                      rows={4}
                      value={notes}
                      onChange={(e) => setNotes(e.target.value)}
                      placeholder="Правки, комментарии, источники..."
                      className="w-full bg-zinc-900 border border-zinc-800 rounded-xl px-3.5 py-2.5 text-xs text-zinc-100 focus:outline-none focus:border-zinc-600"
                    />
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

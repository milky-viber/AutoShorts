import React from 'react';
import {
  Play,
  Plus,
  RefreshCw,
  Search,
  Clock,
  CheckCircle2,
  Film,
  FileEdit,
  ExternalLink,
  Sparkles,
} from 'lucide-react';

const STATUS_TABS = [
  { id: 'all', label: 'Все' },
  { id: 'ready', label: 'Готовы к выгрузке' },
  { id: 'scheduled', label: 'Запланированы' },
  { id: 'published', label: 'Опубликованы' },
  { id: 'draft', label: 'Черновики' },
];

const STATUS_BADGE = {
  ready: { label: 'Готов', cls: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/25' },
  scheduled: { label: 'Запланирован', cls: 'bg-amber-500/15 text-amber-300 border-amber-500/25' },
  published: { label: 'Опубликован', cls: 'bg-sky-500/15 text-sky-300 border-sky-500/25' },
  draft: { label: 'Черновик', cls: 'bg-zinc-700/40 text-zinc-300 border-zinc-700' },
};

function fmtDuration(sec) {
  if (!sec || !Number.isFinite(sec)) return null;
  const m = Math.floor(sec / 60);
  const s = Math.round(sec % 60);
  return `${m}:${String(s).padStart(2, '0')}`;
}

function fmtSize(bytes) {
  if (!bytes) return '';
  return `${(bytes / (1024 * 1024)).toFixed(1)} МБ`;
}

function fmtSchedule(iso) {
  if (!iso) return null;
  try {
    return new Date(iso).toLocaleString('ru-RU', {
      day: '2-digit',
      month: 'short',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return iso;
  }
}

export default function VideoGrid({
  videos,
  channels,
  selectedChannel,
  statusFilter,
  onStatusFilter,
  searchQuery,
  onSearchQuery,
  onSelectVideo,
  onAddVideo,
  onRefresh,
  refreshing,
}) {
  const channelMap = React.useMemo(() => {
    const map = {};
    channels.forEach((c) => {
      map[c.id] = c;
    });
    return map;
  }, [channels]);

  return (
    <main className="flex-1 flex flex-col min-w-0 bg-[#09090b] overflow-hidden">
      {/* Top Bar */}
      <header className="px-6 py-4 border-b border-zinc-800/80 flex flex-wrap items-center justify-between gap-4 bg-[#0b0b0e]">
        <div className="min-w-0">
          <div className="flex items-center gap-2.5">
            {selectedChannel && (
              <span
                className="w-3 h-3 rounded-full shrink-0"
                style={{ backgroundColor: selectedChannel.color || '#f43f5e' }}
              />
            )}
            <h2 className="text-lg font-bold text-zinc-100 tracking-tight truncate">
              {selectedChannel ? selectedChannel.name : 'Все ролики'}
            </h2>
            <span className="text-xs font-mono px-2 py-0.5 rounded-md bg-zinc-900 border border-zinc-800 text-zinc-400 tabular-nums">
              {videos.length}
            </span>
          </div>
          <p className="text-xs text-zinc-500 mt-0.5 truncate">
            {selectedChannel?.description ||
              'Готовые ролики появляются здесь автоматически после создания агентом или ручного добавления'}
          </p>
        </div>

        <div className="flex items-center gap-2">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-zinc-500 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => onSearchQuery(e.target.value)}
              placeholder="Поиск ролика..."
              className="bg-zinc-900 border border-zinc-800 rounded-xl pl-8 pr-3 py-1.5 text-xs text-zinc-100 placeholder:text-zinc-500 focus:outline-none focus:border-zinc-600 w-48"
            />
          </div>

          <button
            type="button"
            onClick={onRefresh}
            title="Обновить список"
            className="p-2 rounded-xl bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-zinc-400 hover:text-zinc-100 transition-colors cursor-pointer"
          >
            <RefreshCw className={`w-4 h-4 ${refreshing ? 'animate-spin' : ''}`} />
          </button>

          <button
            type="button"
            onClick={onAddVideo}
            className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold text-white bg-rose-600 hover:bg-rose-500 active:scale-[0.97] transition-all cursor-pointer shadow-lg shadow-rose-600/20"
          >
            <Plus className="w-4 h-4" />
            <span>Добавить ролик</span>
          </button>
        </div>
      </header>

      {/* Filter Tabs */}
      <div className="px-6 py-3 border-b border-zinc-800/60 flex items-center gap-1.5 overflow-x-auto bg-[#09090b]">
        {STATUS_TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => onStatusFilter(tab.id)}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-colors cursor-pointer ${
              statusFilter === tab.id
                ? 'bg-zinc-800 text-white'
                : 'text-zinc-400 hover:text-zinc-200 hover:bg-zinc-900'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Grid Content */}
      <div className="flex-1 overflow-y-auto p-6">
        {videos.length === 0 ? (
          <div className="h-full min-h-[360px] flex flex-col items-center justify-center text-center max-w-md mx-auto">
            <div className="w-14 h-14 rounded-2xl bg-zinc-900 border border-zinc-800 flex items-center justify-center mb-4">
              <Sparkles className="w-6 h-6 text-rose-400" />
            </div>
            <h3 className="text-base font-semibold text-zinc-100 mb-1.5">
              Пока нет роликов
            </h3>
            <p className="text-xs text-zinc-500 leading-relaxed mb-5">
              Когда агент сделает новый ролик, он автоматически загрузит видео, обложку,
              озвучку и метаданные сюда — тебе останется только нажать «Выгрузить» или
              «Отложить».
            </p>
            <button
              type="button"
              onClick={onAddVideo}
              className="flex items-center gap-2 px-4 py-2.5 rounded-xl text-xs font-semibold text-white bg-zinc-800 hover:bg-zinc-700 border border-zinc-700 transition-colors cursor-pointer"
            >
              <Plus className="w-4 h-4" />
              <span>Загрузить ролик вручную</span>
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-5 gap-4">
            {videos.map((v) => {
              const badge = STATUS_BADGE[v.status] || STATUS_BADGE.draft;
              const ch = v.channelId ? channelMap[v.channelId] : null;
              const dur = fmtDuration(v.durationSec);
              const sched = v.status === 'scheduled' ? fmtSchedule(v.publishAt) : null;

              return (
                <div
                  key={v.id}
                  onClick={() => onSelectVideo(v)}
                  className="group bg-[#111114] border border-zinc-800/90 hover:border-zinc-600 rounded-2xl overflow-hidden flex flex-col cursor-pointer transition-all hover:-translate-y-0.5 hover:shadow-xl hover:shadow-black/40"
                >
                  {/* 9:16 Preview */}
                  <div className="relative aspect-[9/14] bg-zinc-950 overflow-hidden">
                    {v.thumbnailUrl ? (
                      <img
                        src={v.thumbnailUrl}
                        alt={v.title}
                        className="w-full h-full object-cover group-hover:scale-[1.03] transition-transform duration-300"
                      />
                    ) : v.videoUrl ? (
                      <video
                        src={v.videoUrl}
                        muted
                        preload="metadata"
                        className="w-full h-full object-cover"
                      />
                    ) : (
                      <div className="w-full h-full flex flex-col items-center justify-center text-zinc-600 gap-2">
                        <Film className="w-8 h-8" />
                        <span className="text-[11px]">Нет видео</span>
                      </div>
                    )}

                    {/* Gradient overlay */}
                    <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-transparent to-black/40 pointer-events-none" />

                    {/* Top badges */}
                    <div className="absolute top-2.5 left-2.5 right-2.5 flex items-center justify-between gap-2">
                      <span
                        className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border backdrop-blur-md ${badge.cls}`}
                      >
                        {badge.label}
                      </span>
                      {dur && (
                        <span className="text-[10px] font-mono px-1.5 py-0.5 rounded-md bg-black/70 text-zinc-200 backdrop-blur-md tabular-nums">
                          {dur}
                        </span>
                      )}
                    </div>

                    {/* Center play icon on hover */}
                    <div className="absolute inset-0 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity">
                      <div className="w-11 h-11 rounded-full bg-white/15 backdrop-blur-md border border-white/25 flex items-center justify-center">
                        <Play className="w-5 h-5 text-white fill-white ml-0.5" />
                      </div>
                    </div>

                    {/* Bottom channel / size */}
                    <div className="absolute bottom-2.5 left-2.5 right-2.5 flex items-center justify-between gap-2">
                      {ch ? (
                        <span className="inline-flex items-center gap-1.5 text-[10px] font-medium px-2 py-0.5 rounded-md bg-black/70 text-zinc-200 backdrop-blur-md truncate">
                          <span
                            className="w-1.5 h-1.5 rounded-full shrink-0"
                            style={{ backgroundColor: ch.color || '#f43f5e' }}
                          />
                          <span className="truncate">{ch.name}</span>
                        </span>
                      ) : (
                        <span />
                      )}
                      {v.fileSizeBytes > 0 && (
                        <span className="text-[10px] font-mono text-zinc-300 bg-black/60 px-1.5 py-0.5 rounded-md tabular-nums">
                          {fmtSize(v.fileSizeBytes)}
                        </span>
                      )}
                    </div>
                  </div>

                  {/* Card Footer */}
                  <div className="p-3.5 flex-1 flex flex-col justify-between gap-2">
                    <div>
                      <h3 className="text-xs font-semibold text-zinc-100 line-clamp-2 leading-snug">
                        {v.title}
                      </h3>
                      {v.description && (
                        <p className="text-[11px] text-zinc-500 line-clamp-1 mt-1">
                          {v.description}
                        </p>
                      )}
                    </div>

                    <div className="flex items-center justify-between text-[11px] pt-1 border-t border-zinc-800/70">
                      {sched ? (
                        <span className="inline-flex items-center gap-1 text-amber-400 font-medium">
                          <Clock className="w-3 h-3" />
                          {sched}
                        </span>
                      ) : v.youtubeUrl ? (
                        <a
                          href={v.youtubeUrl}
                          target="_blank"
                          rel="noreferrer"
                          onClick={(e) => e.stopPropagation()}
                          className="inline-flex items-center gap-1 text-sky-400 hover:text-sky-300 font-medium"
                        >
                          <CheckCircle2 className="w-3 h-3" />
                          <span>Открыть на YouTube</span>
                          <ExternalLink className="w-2.5 h-2.5" />
                        </a>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-zinc-500">
                          <FileEdit className="w-3 h-3" />
                          <span>Открыть и выгрузить</span>
                        </span>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </main>
  );
}

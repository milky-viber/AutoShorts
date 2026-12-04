import React from 'react';
import {
  Clapperboard,
  Plus,
  Layers,
  History,
  ExternalLink,
  Pencil,
  Trash2,
  Wifi,
  WifiOff,
  Youtube,
} from 'lucide-react';

export default function Sidebar({
  channels,
  selectedChannelId,
  onSelectChannel,
  videoCountByChannel,
  totalVideos,
  ytStatus,
  onAddChannel,
  onEditChannel,
  onDeleteChannel,
  onOpenHistory,
}) {
  return (
    <aside className="w-68 shrink-0 bg-[#0c0c0f] border-r border-zinc-800/80 flex flex-col h-full">
      {/* Brand */}
      <div className="px-5 py-4 border-b border-zinc-800/80 flex items-center gap-3">
        <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-rose-500 to-orange-500 flex items-center justify-center shadow-lg shadow-rose-500/20 shrink-0">
          <Clapperboard className="w-5 h-5 text-white" />
        </div>
        <div className="min-w-0">
          <h1 className="text-sm font-bold text-zinc-100 tracking-tight truncate">
            AutomatedShorts
          </h1>
          <p className="text-[11px] text-zinc-500 truncate">Единый дашборд студии</p>
        </div>
      </div>

      {/* Main Nav */}
      <div className="p-3 space-y-1">
        <button
          type="button"
          onClick={() => onSelectChannel('all')}
          className={`w-full flex items-center justify-between px-3 py-2 rounded-xl text-xs font-medium transition-colors cursor-pointer ${
            selectedChannelId === 'all'
              ? 'bg-zinc-800 text-white'
              : 'text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200'
          }`}
        >
          <span className="flex items-center gap-2.5">
            <Layers className="w-4 h-4 text-zinc-400" />
            <span>Все ролики</span>
          </span>
          <span className="font-mono text-[11px] px-2 py-0.5 rounded-md bg-zinc-900 text-zinc-400 tabular-nums">
            {totalVideos}
          </span>
        </button>

        <button
          type="button"
          onClick={onOpenHistory}
          className="w-full flex items-center justify-between px-3 py-2 rounded-xl text-xs font-medium text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200 transition-colors cursor-pointer"
        >
          <span className="flex items-center gap-2.5">
            <History className="w-4 h-4 text-zinc-400" />
            <span>Очередь и история</span>
          </span>
        </button>
      </div>

      {/* Channels List */}
      <div className="px-4 pt-3 pb-2 flex items-center justify-between">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
          Каналы ({channels.length})
        </span>
        <button
          type="button"
          onClick={onAddChannel}
          className="flex items-center gap-1 text-[11px] font-medium text-rose-400 hover:text-rose-300 transition-colors cursor-pointer"
        >
          <Plus className="w-3.5 h-3.5" />
          <span>Добавить</span>
        </button>
      </div>

      <div className="flex-1 overflow-y-auto px-3 pb-3 space-y-1">
        {channels.length === 0 ? (
          <div className="px-3 py-4 rounded-xl border border-dashed border-zinc-800 text-center">
            <p className="text-xs text-zinc-500 mb-2">Каналов пока нет</p>
            <button
              type="button"
              onClick={onAddChannel}
              className="text-xs font-medium text-zinc-200 bg-zinc-800 hover:bg-zinc-700 px-3 py-1.5 rounded-lg transition-colors cursor-pointer"
            >
              + Создать канал
            </button>
          </div>
        ) : (
          channels.map((ch) => {
            const active = selectedChannelId === ch.id;
            const linkedAccount = ytStatus.accounts?.find(
              (a) => a.account_id === ch.youtubeAccountId
            );
            return (
              <div
                key={ch.id}
                className={`group flex items-center justify-between px-3 py-2 rounded-xl text-xs transition-colors cursor-pointer ${
                  active
                    ? 'bg-zinc-800 text-white'
                    : 'text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200'
                }`}
                onClick={() => onSelectChannel(ch.id)}
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <span
                    className="w-2.5 h-2.5 rounded-full shrink-0"
                    style={{ backgroundColor: ch.color || '#f43f5e' }}
                  />
                  <div className="min-w-0">
                    <div className="font-medium truncate">{ch.name}</div>
                    {linkedAccount && (
                      <div className="text-[10px] text-zinc-500 truncate flex items-center gap-1">
                        <Youtube className="w-2.5 h-2.5 text-red-500 shrink-0" />
                        <span className="truncate">{linkedAccount.title}</span>
                      </div>
                    )}
                  </div>
                </div>

                <div className="flex items-center gap-1 shrink-0">
                  <button
                    type="button"
                    title="Редактировать канал"
                    onClick={(e) => {
                      e.stopPropagation();
                      onEditChannel(ch);
                    }}
                    className="opacity-0 group-hover:opacity-100 p-1 rounded-md hover:bg-zinc-700 text-zinc-400 hover:text-white transition-all cursor-pointer"
                  >
                    <Pencil className="w-3 h-3" />
                  </button>
                  <button
                    type="button"
                    title="Удалить канал"
                    onClick={(e) => {
                      e.stopPropagation();
                      onDeleteChannel(ch);
                    }}
                    className="opacity-0 group-hover:opacity-100 p-1 rounded-md hover:bg-red-500/20 text-zinc-400 hover:text-red-400 transition-all cursor-pointer"
                  >
                    <Trash2 className="w-3 h-3" />
                  </button>
                  <span className="font-mono text-[11px] px-1.5 py-0.5 rounded-md bg-zinc-900/90 text-zinc-400 tabular-nums">
                    {videoCountByChannel[ch.id] || 0}
                  </span>
                </div>
              </div>
            );
          })
        )}
      </div>

      {/* YouTube Uploader API Status */}
      <div className="p-3 border-t border-zinc-800/80 bg-[#0a0a0d]">
        <div className="rounded-xl bg-zinc-900/80 border border-zinc-800 p-3 space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-[11px] font-semibold text-zinc-300 flex items-center gap-1.5">
              {ytStatus.online ? (
                <Wifi className="w-3.5 h-3.5 text-emerald-400" />
              ) : (
                <WifiOff className="w-3.5 h-3.5 text-amber-400" />
              )}
              YouTube API
            </span>
            <span
              className={`text-[10px] font-medium px-2 py-0.5 rounded-full ${
                ytStatus.online
                  ? 'bg-emerald-500/15 text-emerald-400'
                  : 'bg-amber-500/15 text-amber-400'
              }`}
            >
              {ytStatus.online ? 'Подключено' : 'Не запущено'}
            </span>
          </div>

          <p className="text-[11px] text-zinc-500 leading-relaxed">
            {ytStatus.online
              ? `Аккаунтов OAuth: ${ytStatus.accounts?.length || 0}`
              : 'Запустите youtube-uploader на порту 8000'}
          </p>

          <a
            href={ytStatus.apiUrl || 'http://localhost:8000'}
            target="_blank"
            rel="noreferrer"
            className="w-full flex items-center justify-center gap-1.5 text-[11px] font-medium text-zinc-300 hover:text-white bg-zinc-800 hover:bg-zinc-700 py-1.5 rounded-lg transition-colors"
          >
            <span>Открыть YouTube Hub</span>
            <ExternalLink className="w-3 h-3" />
          </a>
        </div>
      </div>
    </aside>
  );
}

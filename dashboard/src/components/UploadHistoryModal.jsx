import React from 'react';
import { X, Clock, ExternalLink, CheckCircle2, Youtube } from 'lucide-react';

function fmtDate(iso) {
  if (!iso) return '—';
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

export default function UploadHistoryModal({ queueData, onClose }) {
  const localHistory = queueData?.history || [];
  const remoteHistory = queueData?.remoteHistory || [];

  return (
    <div
      className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="bg-[#111114] border border-zinc-800 rounded-2xl w-full max-w-2xl max-h-[82vh] flex flex-col shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-5 py-4 border-b border-zinc-800 flex items-center justify-between">
          <div>
            <h2 className="text-sm font-bold text-zinc-100">Очередь и история публикаций</h2>
            <p className="text-[11px] text-zinc-500">
              Локальные отправки из дашборда и история YouTube Studio Hub
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="w-7 h-7 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-400 hover:text-white flex items-center justify-center cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-6">
          {/* Local dashboard uploads */}
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400 mb-3">
              Отправки из этого дашборда ({localHistory.length})
            </h3>
            {localHistory.length === 0 ? (
              <p className="text-xs text-zinc-500 bg-zinc-900/60 border border-zinc-800/80 rounded-xl p-4 text-center">
                История пуста. Выгруженные и отложенные ролики появятся здесь.
              </p>
            ) : (
              <div className="space-y-2">
                {localHistory.map((item, idx) => (
                  <div
                    key={`${item.batchId}-${idx}`}
                    className="bg-zinc-900/80 border border-zinc-800 rounded-xl p-3 flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <div className="text-xs font-semibold text-zinc-100 truncate">
                        {item.title}
                      </div>
                      <div className="text-[11px] text-zinc-500 flex items-center gap-2 mt-0.5">
                        <span>Отправлено: {fmtDate(item.timestamp)}</span>
                        {item.publishAt && (
                          <span className="inline-flex items-center gap-1 text-amber-400">
                            <Clock className="w-3 h-3" />
                            Публикация: {fmtDate(item.publishAt)}
                          </span>
                        )}
                      </div>
                    </div>
                    <span className="text-[10px] font-mono px-2 py-1 rounded-md bg-zinc-800 text-zinc-400 shrink-0">
                      {item.publishAt ? 'Отложено' : 'Выгружено'}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Remote YouTube Uploader history */}
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400 mb-3 flex items-center gap-1.5">
              <Youtube className="w-3.5 h-3.5 text-red-500" />
              История YouTube Uploader API ({remoteHistory.length})
            </h3>
            {remoteHistory.length === 0 ? (
              <p className="text-xs text-zinc-500 bg-zinc-900/60 border border-zinc-800/80 rounded-xl p-4 text-center">
                Нет записей (или YouTube Uploader API не запущен).
              </p>
            ) : (
              <div className="space-y-2">
                {remoteHistory.slice(0, 20).map((item, idx) => (
                  <div
                    key={`${item.video_id || idx}-${idx}`}
                    className="bg-zinc-900/80 border border-zinc-800 rounded-xl p-3 flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <div className="text-xs font-medium text-zinc-200 truncate flex items-center gap-1.5">
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                        <span className="truncate">{item.title || item.video_id}</span>
                      </div>
                      <div className="text-[11px] text-zinc-500 mt-0.5">
                        {item.channel_title || item.account_id} • {fmtDate(item.uploaded_at || item.timestamp)}
                      </div>
                    </div>
                    {(item.url || item.video_id) && (
                      <a
                        href={item.url || `https://www.youtube.com/watch?v=${item.video_id}`}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-[11px] font-medium text-zinc-300 hover:text-white bg-zinc-800 hover:bg-zinc-700 px-2.5 py-1.5 rounded-lg shrink-0"
                      >
                        <span>YouTube</span>
                        <ExternalLink className="w-3 h-3" />
                      </a>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

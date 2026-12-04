import React, { useState } from 'react';
import { X, Upload, Film, Image as ImageIcon } from 'lucide-react';

export default function AddVideoModal({ channels, defaultChannelId, onCreated, onClose }) {
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [tags, setTags] = useState('shorts');
  const [channelId, setChannelId] = useState(
    defaultChannelId && defaultChannelId !== 'all' ? defaultChannelId : ''
  );
  const [videoFile, setVideoFile] = useState(null);
  const [thumbFile, setThumbFile] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!title.trim()) {
      setError('Введите название ролика');
      return;
    }

    setSubmitting(true);
    setError('');
    try {
      const fd = new FormData();
      fd.append('title', title.trim());
      fd.append('description', description);
      fd.append('tags', tags);
      if (channelId) fd.append('channelId', channelId);
      if (videoFile) fd.append('video_file', videoFile);
      if (thumbFile) fd.append('thumbnail_file', thumbFile);

      const resp = await fetch('/api/videos', { method: 'POST', body: fd });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || 'Не удалось добавить ролик');
      onCreated(data);
      onClose();
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
      onClick={onClose}
    >
      <div
        className="bg-[#111114] border border-zinc-800 rounded-2xl w-full max-w-lg shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-5 py-4 border-b border-zinc-800 flex items-center justify-between">
          <h2 className="text-sm font-bold text-zinc-100">Добавить ролик вручную</h2>
          <button
            type="button"
            onClick={onClose}
            className="w-7 h-7 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-400 hover:text-white flex items-center justify-center cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-4">
          {error && (
            <div className="text-xs text-red-400 bg-red-500/10 border border-red-500/20 rounded-lg px-3 py-2">
              {error}
            </div>
          )}

          <div>
            <label className="block text-xs font-medium text-zinc-400 mb-1.5">
              Заголовок ролика *
            </label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Название для YouTube Shorts"
              className="w-full bg-zinc-900 border border-zinc-800 rounded-xl px-3.5 py-2 text-sm text-zinc-100 focus:outline-none focus:border-zinc-600"
              autoFocus
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-zinc-400 mb-1.5">Канал</label>
            <select
              value={channelId}
              onChange={(e) => setChannelId(e.target.value)}
              className="w-full bg-zinc-900 border border-zinc-800 rounded-xl px-3.5 py-2 text-sm text-zinc-100 focus:outline-none focus:border-zinc-600"
            >
              <option value="">Без канала</option>
              {channels.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <label className="flex flex-col items-center justify-center gap-1.5 p-4 rounded-xl border border-dashed border-zinc-700 hover:border-zinc-500 bg-zinc-900/60 cursor-pointer transition-colors">
              <Film className="w-5 h-5 text-zinc-400" />
              <span className="text-xs font-medium text-zinc-200 truncate max-w-full">
                {videoFile ? videoFile.name : 'Видео (.mp4)'}
              </span>
              <span className="text-[10px] text-zinc-500">Нажмите чтобы выбрать</span>
              <input
                type="file"
                accept="video/*"
                className="hidden"
                onChange={(e) => setVideoFile(e.target.files?.[0] || null)}
              />
            </label>

            <label className="flex flex-col items-center justify-center gap-1.5 p-4 rounded-xl border border-dashed border-zinc-700 hover:border-zinc-500 bg-zinc-900/60 cursor-pointer transition-colors">
              <ImageIcon className="w-5 h-5 text-zinc-400" />
              <span className="text-xs font-medium text-zinc-200 truncate max-w-full">
                {thumbFile ? thumbFile.name : 'Обложка (опц.)'}
              </span>
              <span className="text-[10px] text-zinc-500">JPG / PNG / WebP</span>
              <input
                type="file"
                accept="image/*"
                className="hidden"
                onChange={(e) => setThumbFile(e.target.files?.[0] || null)}
              />
            </label>
          </div>

          <div>
            <label className="block text-xs font-medium text-zinc-400 mb-1.5">Описание</label>
            <textarea
              rows={3}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Описание ролика и хэштеги..."
              className="w-full bg-zinc-900 border border-zinc-800 rounded-xl px-3.5 py-2 text-xs text-zinc-100 focus:outline-none focus:border-zinc-600 resize-none"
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

          <div className="pt-2 flex justify-end gap-2">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-xl text-xs font-medium text-zinc-400 hover:text-zinc-200 bg-zinc-900 hover:bg-zinc-800 cursor-pointer"
            >
              Отмена
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold text-white bg-rose-600 hover:bg-rose-500 disabled:opacity-50 cursor-pointer"
            >
              <Upload className="w-3.5 h-3.5" />
              <span>{submitting ? 'Загрузка...' : 'Добавить в дашборд'}</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

import React, { useState, useEffect, useCallback, useMemo } from 'react';
import Sidebar from './components/Sidebar';
import VideoGrid from './components/VideoGrid';
import VideoDetailModal from './components/VideoDetailModal';
import ChannelModal from './components/ChannelModal';
import AddVideoModal from './components/AddVideoModal';
import UploadHistoryModal from './components/UploadHistoryModal';

export default function App() {
  const [channels, setChannels] = useState([]);
  const [videos, setVideos] = useState([]);
  const [ytStatus, setYtStatus] = useState({
    online: false,
    apiUrl: 'http://localhost:8000',
    accounts: [],
    categories: {},
  });
  const [queueData, setQueueData] = useState({ lastScheduled: {}, history: [], remoteHistory: [] });

  const [selectedChannelId, setSelectedChannelId] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [refreshing, setRefreshing] = useState(false);

  const [activeVideoId, setActiveVideoId] = useState(null);
  const [channelModalState, setChannelModalState] = useState(null); // null | { mode: 'create' } | { mode: 'edit', channel }
  const [isAddVideoOpen, setIsAddVideoOpen] = useState(false);
  const [isHistoryOpen, setIsHistoryOpen] = useState(false);

  const fetchAll = useCallback(async (showSpinner = false) => {
    if (showSpinner) setRefreshing(true);
    try {
      const [chRes, vidRes, ytRes, qRes] = await Promise.all([
        fetch('/api/channels'),
        fetch('/api/videos'),
        fetch('/api/youtube/status'),
        fetch('/api/youtube/queue'),
      ]);
      if (chRes.ok) setChannels(await chRes.json());
      if (vidRes.ok) setVideos(await vidRes.json());
      if (ytRes.ok) setYtStatus(await ytRes.json());
      if (qRes.ok) setQueueData(await qRes.json());
    } catch {
      // ignore while server restarts
    } finally {
      if (showSpinner) setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    fetchAll(true);
    const timer = setInterval(() => fetchAll(false), 5000);
    return () => clearInterval(timer);
  }, [fetchAll]);

  const videoCountByChannel = useMemo(() => {
    const counts = {};
    videos.forEach((v) => {
      if (v.channelId) counts[v.channelId] = (counts[v.channelId] || 0) + 1;
    });
    return counts;
  }, [videos]);

  const selectedChannel = useMemo(
    () => (selectedChannelId === 'all' ? null : channels.find((c) => c.id === selectedChannelId) || null),
    [channels, selectedChannelId]
  );

  const filteredVideos = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return videos.filter((v) => {
      if (selectedChannelId !== 'all' && v.channelId !== selectedChannelId) return false;
      if (statusFilter !== 'all' && v.status !== statusFilter) return false;
      if (q) {
        const hay = `${v.title || ''} ${v.description || ''} ${v.tags || ''} ${v.id || ''}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [videos, selectedChannelId, statusFilter, searchQuery]);

  const activeVideo = useMemo(
    () => (activeVideoId ? videos.find((v) => v.id === activeVideoId) || null : null),
    [videos, activeVideoId]
  );

  const handleSaveChannel = async (payload, editId) => {
    const url = editId ? `/api/channels/${encodeURIComponent(editId)}` : '/api/channels';
    const method = editId ? 'PATCH' : 'POST';
    const resp = await fetch(url, {
      method,
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.error || 'Не удалось сохранить канал');
    await fetchAll(false);
  };

  const handleDeleteChannel = async (ch) => {
    if (!window.confirm(`Удалить канал «${ch.name}»? (Сами ролики останутся во вкладке «Все ролики»)`)) {
      return;
    }
    const resp = await fetch(`/api/channels/${encodeURIComponent(ch.id)}`, { method: 'DELETE' });
    if (resp.ok) {
      if (selectedChannelId === ch.id) setSelectedChannelId('all');
      await fetchAll(false);
    }
  };

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-[#09090b] text-zinc-100">
      <Sidebar
        channels={channels}
        selectedChannelId={selectedChannelId}
        onSelectChannel={setSelectedChannelId}
        videoCountByChannel={videoCountByChannel}
        totalVideos={videos.length}
        ytStatus={ytStatus}
        onAddChannel={() => setChannelModalState({ mode: 'create' })}
        onEditChannel={(channel) => setChannelModalState({ mode: 'edit', channel })}
        onDeleteChannel={handleDeleteChannel}
        onOpenHistory={() => setIsHistoryOpen(true)}
      />

      <VideoGrid
        videos={filteredVideos}
        channels={channels}
        selectedChannel={selectedChannel}
        statusFilter={statusFilter}
        onStatusFilter={setStatusFilter}
        searchQuery={searchQuery}
        onSearchQuery={setSearchQuery}
        onSelectVideo={(v) => setActiveVideoId(v.id)}
        onAddVideo={() => setIsAddVideoOpen(true)}
        onRefresh={() => fetchAll(true)}
        refreshing={refreshing}
      />

      {activeVideo && (
        <VideoDetailModal
          video={activeVideo}
          channels={channels}
          ytStatus={ytStatus}
          onUpdated={() => fetchAll(false)}
          onDeleted={() => {
            setActiveVideoId(null);
            fetchAll(false);
          }}
          onClose={() => setActiveVideoId(null)}
        />
      )}

      {channelModalState && (
        <ChannelModal
          channel={channelModalState.mode === 'edit' ? channelModalState.channel : null}
          ytAccounts={ytStatus.accounts}
          onSave={handleSaveChannel}
          onClose={() => setChannelModalState(null)}
        />
      )}

      {isAddVideoOpen && (
        <AddVideoModal
          channels={channels}
          defaultChannelId={selectedChannelId}
          onCreated={() => fetchAll(false)}
          onClose={() => setIsAddVideoOpen(false)}
        />
      )}

      {isHistoryOpen && (
        <UploadHistoryModal
          queueData={queueData}
          onClose={() => setIsHistoryOpen(false)}
        />
      )}
    </div>
  );
}

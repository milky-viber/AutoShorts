import fs from 'fs';
import path from 'path';
import { execSync } from 'child_process';

const YT_API_BASE = process.env.YOUTUBE_UPLOADER_URL || 'http://localhost:8000/api/v1';

function readJson(filePath, fallback) {
  try {
    if (!fs.existsSync(filePath)) return fallback;
    return JSON.parse(fs.readFileSync(filePath, 'utf-8'));
  } catch {
    return fallback;
  }
}

function writeJson(filePath, data) {
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  fs.writeFileSync(filePath, JSON.stringify(data, null, 2), 'utf-8');
}

function sendJson(res, status, data) {
  res.statusCode = status;
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.end(JSON.stringify(data));
}

function readRawBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    req.on('data', (chunk) => chunks.push(chunk));
    req.on('end', () => resolve(Buffer.concat(chunks)));
    req.on('error', reject);
  });
}

async function readJsonBody(req) {
  const buf = await readRawBody(req);
  if (!buf.length) return {};
  return JSON.parse(buf.toString('utf-8'));
}

function slugify(str) {
  const base = String(str || '')
    .toLowerCase()
    .replace(/[^a-z0-9а-яё_-]+/gi, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 56);
  return base || `item-${Date.now()}`;
}

function probeDuration(filePath) {
  try {
    const out = execSync(
      `ffprobe -v error -show_entries format=duration -of default=noprint_wrappers=1:nokey=1 "${filePath}"`,
      { encoding: 'utf-8', stdio: ['ignore', 'pipe', 'ignore'] }
    ).trim();
    const val = parseFloat(out);
    return Number.isFinite(val) ? Math.round(val * 100) / 100 : null;
  } catch {
    return null;
  }
}

/**
 * Простой парсер multipart/form-data без внешних зависимостей
 */
function parseMultipart(buffer, contentType) {
  const match = /boundary=(?:"([^"]+)"|([^;]+))/i.exec(contentType || '');
  if (!match) return { fields: {}, files: {} };
  const boundary = match[1] || match[2];
  const delim = Buffer.from(`--${boundary}`);
  const fields = {};
  const files = {};

  let pos = buffer.indexOf(delim);
  while (pos !== -1) {
    pos += delim.length;
    if (buffer[pos] === 45 && buffer[pos + 1] === 45) break; // --
    if (buffer[pos] === 13 && buffer[pos + 1] === 10) pos += 2; // \r\n

    const headerEnd = buffer.indexOf(Buffer.from('\r\n\r\n'), pos);
    if (headerEnd === -1) break;

    const headerStr = buffer.slice(pos, headerEnd).toString('utf-8');
    const bodyStart = headerEnd + 4;
    const nextDelim = buffer.indexOf(delim, bodyStart);
    if (nextDelim === -1) break;

    // Trim trailing \r\n before boundary
    let bodyEnd = nextDelim;
    if (buffer[bodyEnd - 2] === 13 && buffer[bodyEnd - 1] === 10) {
      bodyEnd -= 2;
    }
    const content = buffer.slice(bodyStart, bodyEnd);

    const nameMatch = /name="([^"]+)"/i.exec(headerStr);
    const filenameMatch = /filename="([^"]*)"/i.exec(headerStr);
    if (nameMatch) {
      const fieldName = nameMatch[1];
      if (filenameMatch && filenameMatch[1]) {
        const typeMatch = /Content-Type:\s*([^\r\n]+)/i.exec(headerStr);
        files[fieldName] = {
          filename: filenameMatch[1],
          contentType: typeMatch ? typeMatch[1].trim() : 'application/octet-stream',
          data: content,
        };
      } else {
        fields[fieldName] = content.toString('utf-8');
      }
    }

    pos = nextDelim;
  }

  return { fields, files };
}

export function studioApiPlugin(dashboardDir) {
  const projectRoot = path.resolve(dashboardDir, '..');
  const dataDir = path.join(projectRoot, 'data');
  const videosDir = path.join(projectRoot, 'videos');
  const channelsFile = path.join(dataDir, 'channels.json');
  const videosFile = path.join(dataDir, 'videos.json');
  const queueFile = path.join(dataDir, 'upload_queue.json');

  // Храним связь batchId -> { videoId, publishAt } для автообновления статуса видео при поллинге
  const activeBatches = new Map();

  function syncVideosWithDisk() {
    fs.mkdirSync(videosDir, { recursive: true });
    let videos = readJson(videosFile, []);
    const existingIds = new Set(videos.map((v) => v.id));
    let changed = false;

    // Автообнаружение папок в videos/, если агент положил туда файлы напрямую
    const entries = fs.readdirSync(videosDir, { withFileTypes: true });
    for (const ent of entries) {
      if (!ent.isDirectory() || ent.name.startsWith('.')) continue;
      if (existingIds.has(ent.name)) continue;

      const folder = path.join(videosDir, ent.name);
      const metaPath = path.join(folder, 'meta.json');
      if (fs.existsSync(metaPath)) {
        const meta = readJson(metaPath, null);
        if (meta && meta.id) {
          videos.unshift(meta);
          existingIds.add(meta.id);
          changed = true;
          continue;
        }
      }

      const files = fs.readdirSync(folder);
      const videoFile = files.find((f) => /\.(mp4|mov|webm|mkv)$/i.test(f) && !f.startsWith('.'));
      if (videoFile) {
        const thumbFile = files.find((f) => /\.(jpg|jpeg|png|webp)$/i.test(f) && !f.startsWith('.'));
        const fullV = path.join(folder, videoFile);
        const now = new Date().toISOString();
        const rec = {
          id: ent.name,
          title: ent.name.replace(/[-_]+/g, ' '),
          description: '',
          tags: 'shorts',
          categoryId: '24',
          privacyStatus: 'public',
          channelId: '',
          accountId: '',
          status: 'ready',
          durationSec: probeDuration(fullV),
          fileSizeBytes: fs.statSync(fullV).size,
          videoPath: `${ent.name}/${videoFile}`,
          thumbnailPath: thumbFile ? `${ent.name}/${thumbFile}` : null,
          voicePath: null,
          wordsPath: null,
          script: '',
          notes: '',
          publishAt: null,
          youtubeUrl: null,
          youtubeVideoId: null,
          createdAt: now,
          updatedAt: now,
        };
        videos.unshift(rec);
        existingIds.add(rec.id);
        changed = true;
      }
    }

    if (changed) {
      writeJson(videosFile, videos);
    }

    // Обогащаем актуальными ссылками и проверкой наличия файлов на диске
    return videos.map((v) => {
      const videoFull = v.videoPath ? path.join(videosDir, v.videoPath) : null;
      const thumbFull = v.thumbnailPath ? path.join(videosDir, v.thumbnailPath) : null;
      const voiceFull = v.voicePath ? path.join(videosDir, v.voicePath) : null;
      const hasVideo = Boolean(videoFull && fs.existsSync(videoFull));
      const hasThumbnail = Boolean(thumbFull && fs.existsSync(thumbFull));
      const hasVoice = Boolean(voiceFull && fs.existsSync(voiceFull));

      return {
        ...v,
        hasVideo,
        hasThumbnail,
        hasVoice,
        videoUrl: hasVideo ? `/media/${encodeURI(v.videoPath)}` : null,
        thumbnailUrl: hasThumbnail ? `/media/${encodeURI(v.thumbnailPath)}` : null,
        voiceUrl: hasVoice ? `/media/${encodeURI(v.voicePath)}` : null,
      };
    });
  }

  return {
    name: 'automated-shorts-studio-api',
    configureServer(server) {
      // 1. Стриминг медиафайлов из videos/ с поддержкой Range
      server.middlewares.use((req, res, next) => {
        if (!req.url || !req.url.startsWith('/media/')) return next();

        const cleanRel = decodeURIComponent(req.url.replace(/^\/media\//, '').split('?')[0]);
        const filePath = path.resolve(videosDir, cleanRel);

        if (!filePath.startsWith(videosDir) || !fs.existsSync(filePath) || fs.statSync(filePath).isDirectory()) {
          res.statusCode = 404;
          return res.end('Media not found');
        }

        const stat = fs.statSync(filePath);
        const fileSize = stat.size;
        const ext = path.extname(filePath).toLowerCase();
        const mimeMap = {
          '.mp4': 'video/mp4',
          '.mov': 'video/quicktime',
          '.webm': 'video/webm',
          '.mkv': 'video/x-matroska',
          '.mp3': 'audio/mpeg',
          '.wav': 'audio/wav',
          '.m4a': 'audio/mp4',
          '.jpg': 'image/jpeg',
          '.jpeg': 'image/jpeg',
          '.png': 'image/png',
          '.webp': 'image/webp',
          '.json': 'application/json',
          '.txt': 'text/plain; charset=utf-8',
        };
        const contentType = mimeMap[ext] || 'application/octet-stream';

        const range = req.headers.range;
        if (range) {
          const parts = range.replace(/bytes=/, '').split('-');
          const start = parseInt(parts[0], 10);
          const end = parts[1] ? parseInt(parts[1], 10) : fileSize - 1;
          const chunkSize = end - start + 1;
          res.writeHead(206, {
            'Content-Range': `bytes ${start}-${end}/${fileSize}`,
            'Accept-Ranges': 'bytes',
            'Content-Length': chunkSize,
            'Content-Type': contentType,
          });
          fs.createReadStream(filePath, { start, end }).pipe(res);
        } else {
          res.writeHead(200, {
            'Content-Length': fileSize,
            'Accept-Ranges': 'bytes',
            'Content-Type': contentType,
          });
          fs.createReadStream(filePath).pipe(res);
        }
      });

      // 2. REST API дашборда
      server.middlewares.use(async (req, res, next) => {
        if (!req.url || !req.url.startsWith('/api/')) return next();

        const urlObj = new URL(req.url, 'http://localhost');
        const pathname = urlObj.pathname;
        const method = req.method || 'GET';

        try {
          // --- CHANNELS ---
          if (pathname === '/api/channels' && method === 'GET') {
            return sendJson(res, 200, readJson(channelsFile, []));
          }

          if (pathname === '/api/channels' && method === 'POST') {
            const body = await readJsonBody(req);
            const channels = readJson(channelsFile, []);
            const id = slugify(body.id || body.name);
            if (channels.some((c) => c.id === id)) {
              return sendJson(res, 409, { error: `Канал с ID "${id}" уже существует` });
            }
            const channel = {
              id,
              name: (body.name || id).trim(),
              description: (body.description || '').trim(),
              color: body.color || '#f43f5e',
              youtubeAccountId: body.youtubeAccountId || '',
              defaultCategoryId: String(body.defaultCategoryId || '24'),
              defaultTags: body.defaultTags || 'shorts',
              defaultPrivacy: body.defaultPrivacy || 'public',
              createdAt: new Date().toISOString(),
            };
            channels.push(channel);
            writeJson(channelsFile, channels);
            return sendJson(res, 201, channel);
          }

          const channelMatch = /^\/api\/channels\/([^/]+)$/.exec(pathname);
          if (channelMatch) {
            const chId = decodeURIComponent(channelMatch[1]);
            const channels = readJson(channelsFile, []);
            const idx = channels.findIndex((c) => c.id === chId);
            if (idx === -1) return sendJson(res, 404, { error: 'Канал не найден' });

            if (method === 'PATCH') {
              const body = await readJsonBody(req);
              channels[idx] = { ...channels[idx], ...body, id: chId };
              writeJson(channelsFile, channels);
              return sendJson(res, 200, channels[idx]);
            }

            if (method === 'DELETE') {
              channels.splice(idx, 1);
              writeJson(channelsFile, channels);
              return sendJson(res, 200, { deleted: chId });
            }
          }

          // --- VIDEOS ---
          if (pathname === '/api/videos' && method === 'GET') {
            return sendJson(res, 200, syncVideosWithDisk());
          }

          if (pathname === '/api/videos' && method === 'POST') {
            const ct = req.headers['content-type'] || '';
            let fields = {};
            let files = {};
            if (ct.includes('multipart/form-data')) {
              const raw = await readRawBody(req);
              const parsed = parseMultipart(raw, ct);
              fields = parsed.fields;
              files = parsed.files;
            } else {
              fields = await readJsonBody(req);
            }

            const title = (fields.title || '').trim();
            if (!title) return sendJson(res, 400, { error: 'Укажите название ролика' });

            const videos = readJson(videosFile, []);
            let videoId = slugify(fields.id || title);
            if (videos.some((v) => v.id === videoId)) {
              videoId = `${videoId}-${Date.now().toString().slice(-4)}`;
            }

            const folder = path.join(videosDir, videoId);
            fs.mkdirSync(folder, { recursive: true });

            let videoPath = null;
            let fileSizeBytes = 0;
            let durationSec = null;
            if (files.video_file) {
              const ext = path.extname(files.video_file.filename).toLowerCase() || '.mp4';
              const target = path.join(folder, `final${ext}`);
              fs.writeFileSync(target, files.video_file.data);
              videoPath = `${videoId}/final${ext}`;
              fileSizeBytes = files.video_file.data.length;
              durationSec = probeDuration(target);
            }

            let thumbnailPath = null;
            if (files.thumbnail_file) {
              const ext = path.extname(files.thumbnail_file.filename).toLowerCase() || '.jpg';
              const target = path.join(folder, `thumbnail${ext}`);
              fs.writeFileSync(target, files.thumbnail_file.data);
              thumbnailPath = `${videoId}/thumbnail${ext}`;
            }

            const now = new Date().toISOString();
            const record = {
              id: videoId,
              title,
              description: fields.description || '',
              tags: fields.tags || 'shorts',
              categoryId: String(fields.categoryId || '24'),
              privacyStatus: fields.privacyStatus || 'public',
              channelId: fields.channelId || '',
              accountId: fields.accountId || '',
              status: videoPath ? 'ready' : 'draft',
              durationSec,
              fileSizeBytes,
              videoPath,
              thumbnailPath,
              voicePath: null,
              wordsPath: null,
              script: fields.script || '',
              notes: fields.notes || '',
              publishAt: null,
              youtubeUrl: null,
              youtubeVideoId: null,
              createdAt: now,
              updatedAt: now,
            };

            videos.unshift(record);
            writeJson(videosFile, videos);
            writeJson(path.join(folder, 'meta.json'), record);
            return sendJson(res, 201, record);
          }

          const videoThumbMatch = /^\/api\/videos\/([^/]+)\/thumbnail$/.exec(pathname);
          if (videoThumbMatch && method === 'POST') {
            const videoId = decodeURIComponent(videoThumbMatch[1]);
            const videos = readJson(videosFile, []);
            const idx = videos.findIndex((v) => v.id === videoId);
            if (idx === -1) return sendJson(res, 404, { error: 'Ролик не найден' });

            const raw = await readRawBody(req);
            const { files } = parseMultipart(raw, req.headers['content-type'] || '');
            if (!files.thumbnail_file) {
              return sendJson(res, 400, { error: 'Файл обложки не передан' });
            }

            const folder = path.join(videosDir, videoId);
            fs.mkdirSync(folder, { recursive: true });
            const ext = path.extname(files.thumbnail_file.filename).toLowerCase() || '.jpg';
            const target = path.join(folder, `thumbnail${ext}`);
            fs.writeFileSync(target, files.thumbnail_file.data);

            videos[idx].thumbnailPath = `${videoId}/thumbnail${ext}`;
            videos[idx].updatedAt = new Date().toISOString();
            writeJson(videosFile, videos);
            writeJson(path.join(folder, 'meta.json'), videos[idx]);
            return sendJson(res, 200, videos[idx]);
          }

          const videoMatch = /^\/api\/videos\/([^/]+)$/.exec(pathname);
          if (videoMatch) {
            const videoId = decodeURIComponent(videoMatch[1]);
            const videos = readJson(videosFile, []);
            const idx = videos.findIndex((v) => v.id === videoId);
            if (idx === -1) return sendJson(res, 404, { error: 'Ролик не найден' });

            if (method === 'PATCH') {
              const body = await readJsonBody(req);
              videos[idx] = {
                ...videos[idx],
                ...body,
                id: videoId,
                updatedAt: new Date().toISOString(),
              };
              writeJson(videosFile, videos);
              const folder = path.join(videosDir, videoId);
              if (fs.existsSync(folder)) {
                writeJson(path.join(folder, 'meta.json'), videos[idx]);
              }
              return sendJson(res, 200, videos[idx]);
            }

            if (method === 'DELETE') {
              videos.splice(idx, 1);
              writeJson(videosFile, videos);
              const folder = path.join(videosDir, videoId);
              if (fs.existsSync(folder)) {
                fs.rmSync(folder, { recursive: true, force: true });
              }
              return sendJson(res, 200, { deleted: videoId });
            }
          }

          // --- YOUTUBE UPLOADER API PROXY (не трогаем сам youtube-uploader) ---
          if (pathname === '/api/youtube/status' && method === 'GET') {
            try {
              const [accResp, catResp] = await Promise.all([
                fetch(`${YT_API_BASE}/accounts`),
                fetch(`${YT_API_BASE}/categories`),
              ]);
              if (!accResp.ok) throw new Error(`HTTP ${accResp.status}`);
              const accounts = await accResp.json();
              const categories = catResp.ok ? await catResp.json() : {};
              return sendJson(res, 200, {
                online: true,
                apiUrl: YT_API_BASE.replace(/\/api\/v1$/, ''),
                accounts,
                categories,
              });
            } catch (err) {
              return sendJson(res, 200, {
                online: false,
                apiUrl: YT_API_BASE.replace(/\/api\/v1$/, ''),
                accounts: [],
                categories: {},
                error: err.message,
              });
            }
          }

          if (pathname === '/api/youtube/queue' && method === 'GET') {
            const localQueue = readJson(queueFile, { lastScheduled: {}, history: [] });
            let remoteHistory = [];
            try {
              const histResp = await fetch(`${YT_API_BASE}/history`);
              if (histResp.ok) remoteHistory = await histResp.json();
            } catch {
              // YouTube uploader offline
            }
            return sendJson(res, 200, {
              ...localQueue,
              remoteHistory,
            });
          }

          if (pathname === '/api/youtube/upload' && method === 'POST') {
            const payload = await readJsonBody(req);
            const {
              videoId,
              accountIds,
              title,
              description = '',
              tags = 'shorts',
              categoryId = '24',
              privacyStatus = 'public',
              publishAt = null,
              madeForKids = false,
            } = payload;

            const videos = readJson(videosFile, []);
            const idx = videos.findIndex((v) => v.id === videoId);
            if (idx === -1) return sendJson(res, 404, { error: 'Ролик не найден' });

            const video = videos[idx];
            const videoFull = video.videoPath ? path.join(videosDir, video.videoPath) : null;
            if (!videoFull || !fs.existsSync(videoFull)) {
              return sendJson(res, 400, { error: 'Видеофайл отсутствует на диске' });
            }

            const formData = new FormData();
            const videoBlob = new Blob([fs.readFileSync(videoFull)], { type: 'video/mp4' });
            formData.append('video_file', videoBlob, path.basename(videoFull));
            formData.append('title', title || video.title);
            formData.append('description', description ?? video.description ?? '');
            formData.append('tags', tags ?? video.tags ?? 'shorts');
            formData.append('category_id', String(categoryId || video.categoryId || '24'));
            // Для отложенной публикации YouTube Data API требует privacy_status=private
            formData.append('privacy_status', publishAt ? 'private' : (privacyStatus || 'public'));
            formData.append('made_for_kids', madeForKids ? 'true' : 'false');

            if (accountIds && accountIds.length > 0) {
              const idsStr = Array.isArray(accountIds) ? accountIds.join(',') : String(accountIds);
              formData.append('account_ids', idsStr);
            }
            if (publishAt) {
              formData.append('publish_at', publishAt);
            }

            if (video.thumbnailPath) {
              const thumbFull = path.join(videosDir, video.thumbnailPath);
              if (fs.existsSync(thumbFull)) {
                const ext = path.extname(thumbFull).toLowerCase();
                const mime = ext === '.png' ? 'image/png' : ext === '.webp' ? 'image/webp' : 'image/jpeg';
                const thumbBlob = new Blob([fs.readFileSync(thumbFull)], { type: mime });
                formData.append('thumbnail_file', thumbBlob, path.basename(thumbFull));
              }
            }

            const uploadResp = await fetch(`${YT_API_BASE}/upload`, {
              method: 'POST',
              body: formData,
            });

            if (!uploadResp.ok) {
              const errText = await uploadResp.text();
              return sendJson(res, uploadResp.status, { error: `YouTube API: ${errText}` });
            }

            const result = await uploadResp.json();
            activeBatches.set(result.batch_id, {
              videoId,
              publishAt: publishAt || null,
            });

            // Сохраняем актуальные метаданные
            videos[idx] = {
              ...video,
              title: title || video.title,
              description: description ?? video.description,
              tags: tags ?? video.tags,
              categoryId: String(categoryId || video.categoryId || '24'),
              privacyStatus: publishAt ? 'private' : (privacyStatus || 'public'),
              publishAt: publishAt || null,
              updatedAt: new Date().toISOString(),
            };
            writeJson(videosFile, videos);

            const queue = readJson(queueFile, { lastScheduled: {}, history: [] });
            if (publishAt && video.channelId) {
              queue.lastScheduled[video.channelId] = publishAt;
            }
            queue.history.unshift({
              batchId: result.batch_id,
              videoId,
              channelId: video.channelId || '',
              title: title || video.title,
              publishAt: publishAt || null,
              tasks: result.tasks || [],
              timestamp: new Date().toISOString(),
            });
            writeJson(queueFile, queue);

            return sendJson(res, 200, {
              success: true,
              batchId: result.batch_id,
              tasks: result.tasks || [],
              publishAt: publishAt || null,
            });
          }

          const batchMatch = /^\/api\/youtube\/batch\/([^/]+)$/.exec(pathname);
          if (batchMatch && method === 'GET') {
            const batchId = decodeURIComponent(batchMatch[1]);
            const resp = await fetch(`${YT_API_BASE}/batch/${batchId}/status`);
            if (!resp.ok) {
              return sendJson(res, resp.status, { error: 'Не удалось получить статус загрузки' });
            }
            const data = await resp.json();

            // Если загрузка завершена успешно — обновляем статус видео в data/videos.json
            if (data.all_completed && activeBatches.has(batchId)) {
              const info = activeBatches.get(batchId);
              const firstSuccess = (data.tasks || []).find((t) => t.status === 'completed');
              if (firstSuccess) {
                const videos = readJson(videosFile, []);
                const idx = videos.findIndex((v) => v.id === info.videoId);
                if (idx !== -1) {
                  videos[idx].status = info.publishAt ? 'scheduled' : 'published';
                  videos[idx].youtubeVideoId = firstSuccess.video_id || null;
                  videos[idx].youtubeUrl =
                    firstSuccess.url ||
                    (firstSuccess.video_id ? `https://www.youtube.com/watch?v=${firstSuccess.video_id}` : null);
                  videos[idx].updatedAt = new Date().toISOString();
                  writeJson(videosFile, videos);
                  const folder = path.join(videosDir, info.videoId);
                  if (fs.existsSync(folder)) {
                    writeJson(path.join(folder, 'meta.json'), videos[idx]);
                  }
                }
              }
              activeBatches.delete(batchId);
            }

            return sendJson(res, 200, data);
          }

          return sendJson(res, 404, { error: `Unknown API route: ${method} ${pathname}` });
        } catch (err) {
          return sendJson(res, 500, { error: err.message || 'Internal Server Error' });
        }
      });
    },
  };
}

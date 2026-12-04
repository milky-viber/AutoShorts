"""YouTube Video Uploader implementation using YouTube Data API v3 resumable upload."""
import mimetypes
import os
import random
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

import httplib2
from googleapiclient.discovery import Resource
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload
from tqdm import tqdm

from src.auth.authenticator import YouTubeAuthenticator
from src.config.settings import (
    CHUNK_SIZE,
    DEFAULT_CATEGORY_ID,
    DEFAULT_PRIVACY_STATUS,
    VALID_PRIVACY_STATUSES,
)

# Retriable status codes and exceptions for resilient resumable uploads
RETRIABLE_STATUS_CODES = [500, 502, 503, 504]
RETRIABLE_EXCEPTIONS = (
    httplib2.HttpLib2Error,
    IOError,
    TimeoutError,
)
MAX_RETRIES = 10


def parse_publish_at(publish_at_raw: Optional[str]) -> Optional[str]:
    """Parses and validates publish_at string into RFC 3339 / ISO 8601 UTC string."""
    if not publish_at_raw or not publish_at_raw.strip():
        return None

    clean_str = publish_at_raw.strip()

    try:
        if clean_str.endswith("Z") or clean_str.endswith("z"):
            clean_str = clean_str[:-1] + "+00:00"

        dt = datetime.fromisoformat(clean_str)

        if dt.tzinfo is None:
            dt = dt.astimezone()

        utc_dt = dt.astimezone(timezone.utc)
        now_utc = datetime.now(timezone.utc)

        if utc_dt <= now_utc:
            raise ValueError(f"Publish time must be in the future. Given: {utc_dt.isoformat()}, now: {now_utc.isoformat()}")

        return utc_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    except Exception as err:
        raise ValueError(f"Invalid scheduled publish date/time '{publish_at_raw}': {err}")


class YouTubeUploader:
    """Manages uploading videos and thumbnails to YouTube via YouTube Data API v3."""

    def __init__(
        self,
        service: Optional[Resource] = None,
        authenticator: Optional[YouTubeAuthenticator] = None,
    ):
        self._service = service
        self.authenticator = authenticator or (YouTubeAuthenticator() if service is None else None)

    @property
    def service(self) -> Resource:
        """Lazy loader for authenticated YouTube service."""
        if self._service is None:
            if self.authenticator is None:
                raise RuntimeError("No YouTube service or authenticator provided.")
            self._service = self.authenticator.get_youtube_service()
        return self._service

    def wait_for_video_processing(
        self,
        video_id: str,
        max_wait_seconds: int = 180,
        poll_interval: int = 5,
        status_callback: Optional[Callable[[str], None]] = None,
    ) -> bool:
        """Polls YouTube until video transcoding and processing is finished.

        This is critical for Shorts and regular videos so that YouTube's transcoder
        does not overwrite the custom thumbnail with an auto-generated frame.
        """
        print(f"[PROCESSING] Waiting for YouTube to finish processing video {video_id}...")
        start_time = time.time()

        while time.time() - start_time < max_wait_seconds:
            try:
                response = self.service.videos().list(
                    part="processingDetails,status",
                    id=video_id,
                ).execute()

                items = response.get("items", [])
                if not items:
                    print(f"[PROCESSING] Video {video_id} not found in API yet, retrying...")
                    time.sleep(poll_interval)
                    continue

                video_item = items[0]
                proc_details = video_item.get("processingDetails", {})
                proc_status = proc_details.get("processingStatus")
                upload_status = video_item.get("status", {}).get("uploadStatus")

                elapsed = int(time.time() - start_time)
                msg = f"Processing status: {proc_status or upload_status} ({elapsed}s elapsed)"
                print(f"[PROCESSING] {msg}")
                if status_callback:
                    status_callback(msg)

                # 'succeeded' means transcoding is completely finished
                if proc_status == "succeeded" or upload_status == "processed":
                    print(f"[PROCESSING] Video {video_id} successfully processed by YouTube in {elapsed}s.")
                    return True

                if proc_status in ["failed", "terminated"]:
                    print(f"[PROCESSING] Video processing {proc_status}: {proc_details.get('processingFailureReason')}")
                    return False

            except Exception as err:
                print(f"[PROCESSING] Polling warning: {err}")

            time.sleep(poll_interval)

        print(f"[PROCESSING] Timed out waiting for video {video_id} processing after {max_wait_seconds}s. Proceeding anyway.")
        return False

    def upload_video(
        self,
        file_path: str | Path,
        title: str,
        description: str = "",
        tags: Optional[list[str]] = None,
        category_id: str = DEFAULT_CATEGORY_ID,
        privacy_status: str = DEFAULT_PRIVACY_STATUS,
        thumbnail_path: Optional[str | Path] = None,
        made_for_kids: bool = False,
        publish_at: Optional[str] = None,
        chunk_size: int = CHUNK_SIZE,
        progress_callback: Optional[Callable[[int, int, float], None]] = None,
        status_callback: Optional[Callable[[str], None]] = None,
    ) -> dict[str, Any]:
        """Uploads a video to YouTube with resumable chunks and exponential backoff retry."""
        video_path = Path(file_path).resolve()
        if not video_path.is_file():
            raise FileNotFoundError(f"Video file not found: {video_path}")

        privacy = privacy_status.lower()
        if privacy not in VALID_PRIVACY_STATUSES:
            raise ValueError(
                f"Invalid privacy status '{privacy_status}'. Must be one of {VALID_PRIVACY_STATUSES}"
            )

        formatted_publish_at = parse_publish_at(publish_at)
        if formatted_publish_at:
            privacy = "private"
            print(f"[UPLOAD] Video is scheduled for release at: {formatted_publish_at}")

        file_size = os.path.getsize(video_path)
        print(f"[UPLOAD] Preparing upload: '{video_path.name}' ({file_size / (1024 * 1024):.2f} MB)")

        status_body: dict[str, Any] = {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": made_for_kids,
            "containsSyntheticMedia": True,  # Использование ИИ: Да
        }
        if formatted_publish_at:
            status_body["publishAt"] = formatted_publish_at

        body = {
            "snippet": {
                "title": title,
                "description": description,
                "tags": tags or [],
                "categoryId": str(category_id),
            },
            "status": status_body,
            "paidProductPlacementDetails": {
                "hasPaidProductPlacement": False,  # Прямой рекламы нет
            },
        }

        media = MediaFileUpload(
            str(video_path),
            chunksize=chunk_size,
            resumable=True,
        )

        request = self.service.videos().insert(
            part="snippet,status,paidProductPlacementDetails",
            body=body,
            media_body=media,
        )

        response = self._execute_resumable_upload(
            request,
            total_bytes=file_size,
            progress_callback=progress_callback,
        )
        video_id = response.get("id")
        video_url = f"https://www.youtube.com/watch?v={video_id}"
        print(f"[UPLOAD] Video uploaded successfully: {video_url}")

        thumbnail_uploaded = False
        if thumbnail_path:
            # Wait for YouTube transcoding to complete so thumbnail is not overwritten
            if status_callback:
                status_callback("Ожидание завершения обработки видео YouTube...")
            self.wait_for_video_processing(video_id=video_id, status_callback=status_callback)

            # Brief grace buffer of 2 seconds
            time.sleep(2)

            if status_callback:
                status_callback("Установка обложки (thumbnail)...")
            thumbnail_uploaded = self.set_thumbnail(video_id=video_id, thumbnail_path=thumbnail_path)

        return {
            "video_id": video_id,
            "url": video_url,
            "title": title,
            "privacy_status": privacy,
            "publish_at": formatted_publish_at,
            "thumbnail_uploaded": thumbnail_uploaded,
            "response": response,
        }

    def _execute_resumable_upload(
        self,
        request: Any,
        total_bytes: int,
        progress_callback: Optional[Callable[[int, int, float], None]] = None,
    ) -> dict[str, Any]:
        """Executes resumable upload chunks with progress tracking and backoff."""
        response = None
        error = None
        retry = 0

        with tqdm(
            total=total_bytes,
            unit="B",
            unit_scale=True,
            unit_divisor=1024,
            desc="Uploading",
            bar_format="{desc}: {percentage:3.0f}%|{bar}| {n_fmt}/{total_fmt} [{elapsed}<{remaining}, {rate_fmt}]",
        ) as pbar:
            last_bytes_transferred = 0

            while response is None:
                try:
                    status, response = request.next_chunk()
                    if status:
                        bytes_transferred = int(status.resumable_progress)
                        delta = bytes_transferred - last_bytes_transferred
                        if delta > 0:
                            pbar.update(delta)
                            last_bytes_transferred = bytes_transferred
                        if progress_callback and total_bytes > 0:
                            pct = min(100.0, (bytes_transferred / total_bytes) * 100.0)
                            progress_callback(bytes_transferred, total_bytes, pct)
                    retry = 0
                except HttpError as err:
                    if err.resp.status in RETRIABLE_STATUS_CODES:
                        error = f"Retriable HTTP error {err.resp.status}: {err}"
                    else:
                        raise
                except RETRIABLE_EXCEPTIONS as err:
                    error = f"Retriable connection error: {err}"

                if error is not None:
                    retry += 1
                    if retry > MAX_RETRIES:
                        raise RuntimeError(f"Exceeded maximum retries ({MAX_RETRIES}). Last error: {error}")

                    sleep_seconds = (2 ** retry) + random.random()
                    print(f"\n[RETRY] {error}. Waiting {sleep_seconds:.1f}s before retry #{retry}...")
                    time.sleep(sleep_seconds)
                    error = None

            remaining = total_bytes - last_bytes_transferred
            if remaining > 0:
                pbar.update(remaining)
            if progress_callback:
                progress_callback(total_bytes, total_bytes, 100.0)

        return response

    def set_thumbnail(self, video_id: str, thumbnail_path: str | Path, retries: int = 3) -> bool:
        """Uploads custom thumbnail for a video with explicit MIME type and retry."""
        thumb_file = Path(thumbnail_path).resolve()
        if not thumb_file.is_file():
            print(f"[WARN] Thumbnail file not found: {thumb_file}")
            return False

        mime_type, _ = mimetypes.guess_type(str(thumb_file))
        if not mime_type or not mime_type.startswith("image/"):
            mime_type = "image/jpeg"

        print(f"[THUMBNAIL] Uploading thumbnail '{thumb_file.name}' ({mime_type}) for video {video_id}...")

        for attempt in range(1, retries + 1):
            try:
                media = MediaFileUpload(str(thumb_file), mimetype=mime_type, resumable=False)
                res = self.service.thumbnails().set(
                    videoId=video_id,
                    media_body=media,
                ).execute()
                print(f"[THUMBNAIL] Thumbnail set successfully for {video_id}. Result: {res}")
                return True
            except Exception as err:
                print(f"[WARN] Thumbnail attempt #{attempt} failed for video {video_id}: {err}")
                if attempt < retries:
                    time.sleep(attempt * 2)

        return False

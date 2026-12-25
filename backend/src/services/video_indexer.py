import logging
import os
import re
import time

import requests
import yt_dlp
from azure.identity import DefaultAzureCredential
from yt_dlp.utils import match_filter_func

from backend.src import settings

logger = logging.getLogger("video-indexer")

MAX_DOWNLOAD_BYTES = 500 * 1024 * 1024
MAX_OCR_LINES = 300


class VideoProcessingError(Exception):
    """A problem with the video or the indexing service (safe to show to the caller)."""


def format_timestamp(value) -> str:
    """Video Indexer times look like '0:00:32.5'; return 'MM:SS' (or 'H:MM:SS')."""
    match = re.match(r"^(\d+):(\d{2}):(\d{2})", str(value or ""))
    if not match:
        return "00:00"
    hours, minutes, seconds = (int(g) for g in match.groups())
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


def _first_start(item: dict) -> str:
    instances = item.get("instances") or [{}]
    return format_timestamp(instances[0].get("start"))


class VideoIndexerService:
    def __init__(self):
        self.account_id = os.getenv("AZURE_VI_ACCOUNT_ID")
        self.location = os.getenv("AZURE_VI_LOCATION")
        self.subscription_id = os.getenv("AZURE_SUBSCRIPTION_ID")
        self.resource_group = os.getenv("AZURE_RESOURCE_GROUP")
        self.vi_name = os.getenv("AZURE_VI_NAME")
        self.credential = DefaultAzureCredential()

    def get_access_token(self):
        """Generates an ARM Access Token."""
        try:
            token_object = self.credential.get_token("https://management.azure.com/.default")
            return token_object.token
        except Exception as e:
            logger.error(f"Failed to get Azure Token: {e}")
            raise

    def get_account_token(self, arm_access_token):
        """Exchanges ARM token for Video Indexer Account Token."""
        url = (
            f"https://management.azure.com/subscriptions/{self.subscription_id}"
            f"/resourceGroups/{self.resource_group}"
            f"/providers/Microsoft.VideoIndexer/accounts/{self.vi_name}"
            f"/generateAccessToken?api-version=2024-01-01"
        )
        headers = {"Authorization": f"Bearer {arm_access_token}"}
        payload = {"permissionType": "Contributor", "scope": "Account"}
        response = requests.post(url, headers=headers, json=payload, timeout=settings.http_timeout_seconds())
        if response.status_code != 200:
            logger.error(f"VI account token failed: {response.status_code} {response.text[:300]}")
            raise VideoProcessingError("Could not get a Video Indexer access token.")
        return response.json().get("accessToken")

    def download_youtube_video(self, url, output_path):
        """
        Download one YouTube video (max length and size are enforced) to
        `output_path`. The caller passes a path inside its own temp directory.
        """
        logger.info(f"Downloading YouTube video: {url}")
        ydl_opts = {
            "format": "best[height<=720]/best",
            "outtmpl": output_path,
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "max_filesize": MAX_DOWNLOAD_BYTES,
            "match_filter": match_filter_func(f"duration <= {settings.max_video_seconds()}"),
            "extractor_args": {"youtube": {"player_client": ["android", "web"]}},
            "http_headers": {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"},
        }
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
        except Exception as e:
            logger.error(f"YouTube download failed: {e}")
            raise VideoProcessingError("The YouTube video could not be downloaded.") from e

        if not os.path.exists(output_path):
            raise VideoProcessingError(
                f"The video was skipped: it is longer than {settings.max_video_seconds()} seconds "
                "or larger than the size limit."
            )
        logger.info("Download complete.")
        return output_path

    def upload_video(self, video_path, video_name):
        """Uploads a LOCAL FILE to Azure Video Indexer."""
        arm_token = self.get_access_token()
        vi_token = self.get_account_token(arm_token)

        api_url = f"https://api.videoindexer.ai/{self.location}/Accounts/{self.account_id}/Videos"
        params = {
            "accessToken": vi_token,
            "name": video_name,
            "privacy": "Private",
            "indexingPreset": "Default",
        }

        logger.info(f"Uploading file {video_path} to Azure...")
        with open(video_path, "rb") as video_file:
            response = requests.post(
                api_url, params=params, files={"file": video_file},
                timeout=max(settings.http_timeout_seconds(), 300),
            )

        if response.status_code != 200:
            logger.error(f"VI upload failed: {response.status_code} {response.text[:300]}")
            raise VideoProcessingError("Uploading the video to Video Indexer failed.")
        return response.json().get("id")

    def wait_for_processing(self, video_id, sleep=time.sleep, clock=time.monotonic):
        """Polls status until complete, failed, or the timeout is reached."""
        logger.info(f"Waiting for video {video_id} to process...")
        deadline = clock() + settings.vi_timeout_seconds()
        while True:
            arm_token = self.get_access_token()
            vi_token = self.get_account_token(arm_token)

            url = f"https://api.videoindexer.ai/{self.location}/Accounts/{self.account_id}/Videos/{video_id}/Index"
            response = requests.get(
                url, params={"accessToken": vi_token}, timeout=settings.http_timeout_seconds()
            )
            if response.status_code != 200:
                logger.error(f"VI status check failed: {response.status_code} {response.text[:300]}")
                raise VideoProcessingError("Checking the Video Indexer status failed.")
            data = response.json()

            state = data.get("state")
            if state == "Processed":
                return data
            if state == "Failed":
                raise VideoProcessingError("Video indexing failed in Azure.")
            if state == "Quarantined":
                raise VideoProcessingError("Video quarantined by Azure (copyright or content policy).")

            if clock() >= deadline:
                raise VideoProcessingError("Video indexing timed out.")
            logger.info(f"Status: {state}... waiting {settings.vi_poll_seconds()}s")
            sleep(settings.vi_poll_seconds())

    def extract_data(self, vi_json):
        """
        Parses the Video Indexer JSON into our state format.
        Every transcript and OCR line starts with its time ("[00:32] text") so
        the auditor can point at where a violation happens. OCR repeats the
        same text on many frames, so duplicates are dropped.
        """
        transcript_lines, ocr_lines, seen = [], [], set()
        for v in vi_json.get("videos", []):
            insights = v.get("insights", {})
            for item in insights.get("transcript", []):
                text = (item.get("text") or "").strip()
                if text:
                    transcript_lines.append(f"[{_first_start(item)}] {text}")
            for item in insights.get("ocr", []):
                text = (item.get("text") or "").strip()
                if text and text.lower() not in seen:
                    seen.add(text.lower())
                    ocr_lines.append(f"[{_first_start(item)}] {text}")

        return {
            "transcript": "\n".join(transcript_lines),
            "ocr_text": ocr_lines[:MAX_OCR_LINES],
            "video_metadata": {
                "duration": vi_json.get("summarizedInsights", {}).get("duration", {}).get("seconds"),
                "platform": "youtube",
            },
        }

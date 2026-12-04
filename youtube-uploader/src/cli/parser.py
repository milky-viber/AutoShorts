"""CLI interface for managing YouTube accounts and uploading videos."""
import argparse
import sys
import uvicorn
from src.auth.account_manager import AccountManager
from src.uploader.youtube_uploader import YouTubeUploader
from src.config.settings import (
    DEFAULT_CATEGORY_ID,
    DEFAULT_PRIVACY_STATUS,
    SERVER_HOST,
    SERVER_PORT,
    VALID_PRIVACY_STATUSES,
)


def run_cli():
    parser = argparse.ArgumentParser(
        description="YouTube Multi-Account Studio Uploader & Dashboard",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", help="Available subcommands")

    # Command: server
    server_parser = subparsers.add_parser("server", help="Launch the Web Dashboard server")
    server_parser.add_argument("--host", default=SERVER_HOST, help="Host to bind server")
    server_parser.add_argument("--port", type=int, default=SERVER_PORT, help="Port to bind server")

    # Command: accounts
    subparsers.add_parser("accounts", help="List all connected YouTube channels")

    # Command: upload
    upload_parser = subparsers.add_parser("upload", help="Upload a video to YouTube")
    upload_parser.add_argument("--file", required=True, help="Path to video file")
    upload_parser.add_argument("--title", required=True, help="Video title")
    upload_parser.add_argument("--description", default="", help="Video description")
    upload_parser.add_argument("--tags", default="", help="Comma separated tags")
    upload_parser.add_argument("--account-id", default=None, help="Channel/Account ID (defaults to first available)")
    upload_parser.add_argument("--category", default=DEFAULT_CATEGORY_ID, help="Category numeric ID")
    upload_parser.add_argument(
        "--privacy",
        default=DEFAULT_PRIVACY_STATUS,
        choices=VALID_PRIVACY_STATUSES,
        help="Privacy status",
    )
    upload_parser.add_argument("--thumbnail", default=None, help="Path to custom thumbnail image")
    upload_parser.add_argument("--made-for-kids", action="store_true", help="COPPA flag")

    args = parser.parse_args()
    account_mgr = AccountManager()

    if args.command == "server" or args.command is None:
        port = getattr(args, "port", SERVER_PORT)
        host = getattr(args, "host", SERVER_HOST)
        print(f"\nYouTube Studio Hub Web Dashboard starting at http://{host}:{port}")
        uvicorn.run("src.server.app:app", host=host, port=port, reload=False)

    elif args.command == "accounts":
        accs = account_mgr.list_accounts()
        if not accs:
            print("\nNo accounts connected. Start web server ('python -m src.main server') to connect channels.")
            return
        print(f"\nConnected YouTube Accounts ({len(accs)}):")
        print("-" * 65)
        for acc in accs:
            print(f"- {acc['title']} [{acc['account_id']}]")
            print(f"  URL: {acc.get('custom_url') or 'N/A'}")
            print(f"  Subscribers: {acc.get('subscriber_count', '0')}")
        print("-" * 65)

    elif args.command == "upload":
        accounts = account_mgr.list_accounts()
        if not accounts:
            print("\nError: No accounts connected yet. Connect an account via dashboard first.")
            sys.exit(1)

        acc_id = args.account_id
        if not acc_id:
            acc_id = accounts[0]["account_id"]
            print(f"[CLI] No account specified. Using first connected account: {accounts[0]['title']} ({acc_id})")

        tags_list = [t.strip() for t in args.tags.split(",") if t.strip()] if args.tags else []

        service = account_mgr.get_authenticated_service(acc_id)
        uploader = YouTubeUploader(service=service)

        res = uploader.upload_video(
            file_path=args.file,
            title=args.title,
            description=args.description,
            tags=tags_list,
            category_id=args.category,
            privacy_status=args.privacy,
            thumbnail_path=args.thumbnail,
            made_for_kids=args.made_for_kids,
        )

        account = account_mgr.get_account(acc_id)
        account_mgr.log_upload({
            "task_id": "cli_upload",
            "account_id": acc_id,
            "channel_title": account.get("title", "Channel") if account else "Channel",
            "video_id": res["video_id"],
            "url": res["url"],
            "title": res["title"],
            "privacy_status": res["privacy_status"],
            "thumbnail_uploaded": res["thumbnail_uploaded"],
        })

        print(f"\nSuccess! Video published at: {res['url']}")


if __name__ == "__main__":
    run_cli()


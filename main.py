import io
import json
from pathlib import Path
from typing import Any
import zipfile

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(
    title="Instagram Non-Followers API",
    description=(
        "Compares Instagram following and followers JSON/ZIP export files to"
        " find accounts not following back."
    ),
    version="0.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def extract_following_usernames(payload: Any) -> set[str]:
  """Extract normalized usernames from an Instagram following export payload."""
  usernames: set[str] = set()

  if isinstance(payload, dict):
    entries = payload.get("relationships_following", [])
  elif isinstance(payload, list):
    entries = payload
  else:
    raise ValueError("Unexpected JSON structure for following export.")

  for item in entries:
    if not isinstance(item, dict):
      continue
    string_list = item.get("string_list_data", [])
    if (
        isinstance(string_list, list)
        and string_list
        and isinstance(string_list[0], dict)
    ):
      value = string_list[0].get("value")
      if isinstance(value, str) and value.strip():
        usernames.add(value.strip().lower())
        continue
    title = item.get("title")
    if isinstance(title, str) and title.strip():
      usernames.add(title.strip().lower())

  return usernames


def extract_followers_usernames(payload: Any) -> set[str]:
  """Extract normalized usernames from an Instagram followers export payload."""
  usernames: set[str] = set()

  if isinstance(payload, dict) and "relationships_followers" in payload:
    entries = payload["relationships_followers"]
  elif isinstance(payload, list):
    entries = payload
  else:
    raise ValueError("Unexpected JSON structure for followers export.")

  for item in entries:
    if not isinstance(item, dict):
      continue
    string_list = item.get("string_list_data", [])
    if (
        isinstance(string_list, list)
        and string_list
        and isinstance(string_list[0], dict)
    ):
      value = string_list[0].get("value")
      if isinstance(value, str) and value.strip():
        usernames.add(value.strip().lower())

  return usernames


def decode_json_bytes(raw_bytes: bytes, source_name: str) -> Any:
  """Decode UTF-8 bytes into a parsed JSON structure."""
  try:
    return json.loads(raw_bytes.decode("utf-8"))
  except (UnicodeDecodeError, json.JSONDecodeError) as exc:
    raise HTTPException(
        status_code=400,
        detail=f"Invalid JSON in '{source_name}': {exc}",
    ) from exc


async def parse_uploaded_json(file: UploadFile) -> Any:
  """Validate and decode an uploaded JSON file."""
  if not file.filename or not file.filename.lower().endswith(".json"):
    raise HTTPException(
        status_code=400,
        detail=f"File '{file.filename}' must be a .json file.",
    )
  raw_bytes = await file.read()
  return decode_json_bytes(raw_bytes, file.filename)


def build_comparison_response(
    following_set: set[str], followers_set: set[str]
) -> dict[str, Any]:
  """Build a standardized comparison result payload."""
  not_following_back = sorted(following_set - followers_set)
  mutuals = sorted(following_set & followers_set)

  return {
      "summary": {
          "following_count": len(following_set),
          "followers_count": len(followers_set),
          "not_following_back_count": len(not_following_back),
          "mutual_count": len(mutuals),
      },
      "not_following_back": [
          {"username": user, "profile_url": f"https://www.instagram.com/{user}/"}
          for user in not_following_back
      ],
  }


@app.get("/", include_in_schema=False)
async def serve_frontend() -> FileResponse:
  """Serve the web UI."""
  index_file = STATIC_DIR / "index.html"
  if not index_file.exists():
    raise HTTPException(status_code=404, detail="Frontend file not found.")
  return FileResponse(index_file)


@app.get("/health")
async def health_check() -> dict[str, str]:
  """Return service health status."""
  return {"status": "ok"}


@app.post("/api/compare")
async def compare_followers(
    following_file: UploadFile = File(
        ..., description="Instagram following JSON export (e.g. following.json)"
    ),
    followers_files: list[UploadFile] = File(
        ...,
        description=(
            "One or more Instagram followers JSON exports (e.g."
            " followers_1.json)"
        ),
    ),
) -> dict[str, Any]:
  """Compare following and one or more followers JSON files."""
  following_data = await parse_uploaded_json(following_file)
  try:
    following_set = extract_following_usernames(following_data)
  except ValueError as exc:
    raise HTTPException(status_code=422, detail=str(exc)) from exc

  followers_set: set[str] = set()
  for f_file in followers_files:
    followers_data = await parse_uploaded_json(f_file)
    try:
      followers_set |= extract_followers_usernames(followers_data)
    except ValueError as exc:
      raise HTTPException(status_code=422, detail=str(exc)) from exc

  return build_comparison_response(following_set, followers_set)


@app.post("/api/compare-zip")
async def compare_zip_export(
    archive_file: UploadFile = File(
        ..., description="Full Instagram data export .zip archive"
    ),
) -> dict[str, Any]:
  """Extract following and followers JSON files from an Instagram .zip export and compare them."""
  if not archive_file.filename or not archive_file.filename.lower().endswith(
      ".zip"
  ):
    raise HTTPException(
        status_code=400, detail="Uploaded file must be a .zip archive."
    )

  raw_bytes = await archive_file.read()
  try:
    zf = zipfile.ZipFile(io.BytesIO(raw_bytes))
  except zipfile.BadZipFile as exc:
    raise HTTPException(
        status_code=400, detail="Invalid or corrupted .zip archive."
    ) from exc

  following_set: set[str] = set()
  followers_set: set[str] = set()
  found_following = False
  found_followers = False

  with zf:
    for member in zf.namelist():
      lower_name = member.lower()
      if not lower_name.endswith(".json") or member.endswith("/"):
        continue
      filename = Path(lower_name).name

      if filename == "following.json":
        payload = decode_json_bytes(zf.read(member), member)
        try:
          following_set |= extract_following_usernames(payload)
          found_following = True
        except ValueError as exc:
          raise HTTPException(status_code=422, detail=str(exc)) from exc

      elif filename.startswith("followers") and filename.endswith(".json"):
        payload = decode_json_bytes(zf.read(member), member)
        try:
          followers_set |= extract_followers_usernames(payload)
          found_followers = True
        except ValueError as exc:
          raise HTTPException(status_code=422, detail=str(exc)) from exc

  if not found_following or not found_followers:
    raise HTTPException(
        status_code=422,
        detail=(
            "Could not locate both following.json and followers*.json inside"
            " the archive."
        ),
    )

  return build_comparison_response(following_set, followers_set)
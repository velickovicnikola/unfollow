import json
from typing import Any

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="Instagram Non-Followers API",
    description=(
        "Compares Instagram following and followers JSON export files to find"
        " accounts not following back."
    ),
    version="0.1.0",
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

  if not isinstance(payload, list):
    raise ValueError("Unexpected JSON structure for followers export.")

  for item in payload:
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


async def parse_uploaded_json(file: UploadFile) -> Any:
  """Validate and decode an uploaded JSON file."""
  if not file.filename or not file.filename.lower().endswith(".json"):
    raise HTTPException(
        status_code=400,
        detail=f"File '{file.filename}' must be a .json file.",
    )
  raw_bytes = await file.read()
  try:
    return json.loads(raw_bytes.decode("utf-8"))
  except (UnicodeDecodeError, json.JSONDecodeError) as exc:
    raise HTTPException(
        status_code=400,
        detail=f"Invalid JSON in file '{file.filename}': {exc}",
    ) from exc


@app.get("/health")
async def health_check() -> dict[str, str]:
  """Return service health status."""
  return {"status": "ok"}


@app.post("/api/compare")
async def compare_followers(
    following_file: UploadFile = File(
        ..., description="Instagram following JSON export (e.g. following.json)"
    ),
    followers_file: UploadFile = File(
        ...,
        description=(
            "Instagram followers JSON export (e.g. followers_1.json)"
        ),
    ),
) -> dict[str, Any]:
  """Compare following and followers lists and return accounts not following back."""
  following_data = await parse_uploaded_json(following_file)
  followers_data = await parse_uploaded_json(followers_file)

  try:
    following_set = extract_following_usernames(following_data)
    followers_set = extract_followers_usernames(followers_data)
  except ValueError as exc:
    raise HTTPException(status_code=422, detail=str(exc)) from exc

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
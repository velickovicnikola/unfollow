# Instagram Non-Followers Checker

A lightweight local web application built with **FastAPI** and vanilla **HTML/JavaScript** that compares your Instagram `following` and `followers` export files to identify accounts that do not follow you back.

All processing runs locally in memory—no Instagram credentials are required and no personal export files are stored or committed.

## Features

- **Web Interface (`/`):** Upload `following.json` alongside one or multiple `followers_*.json` files, or upload a full Instagram `.zip` data export.
- **Instant Filtering:** Search non-followers by username and open profiles directly.
- **REST API (`/docs`):** Interactive Swagger UI with `/health`, `POST /api/compare`, and `POST /api/compare-zip`.

## Local Setup

1. **Clone the repository:**
   ```bash
   git clone [https://github.com/velickovicnikola/unfollow.git](https://github.com/velickovicnikola/unfollow.git)
   cd unfollow
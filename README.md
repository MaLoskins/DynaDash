# DynaDash

A web app for turning datasets into interactive dashboards. Upload a CSV or JSON file, and Claude generates a self-contained HTML/JavaScript dashboard from it. You can keep dashboards private, browse them in a gallery, and share individual ones with other users.

Built with Flask, SQLite, and the Anthropic Claude API.

## How it works

1. You upload a CSV or JSON file. The backend validates it, stores it, and records some metadata (row/column counts, file type).
2. When you ask for a dashboard, the app sends Claude a **schema summary** of your data — column names, types, and lightweight stats from a row sample. The raw dataset never leaves the server.
3. Claude returns a complete HTML document that reads the data from a `window.dynadashData` variable and renders it with Chart.js.
4. The app injects your actual data into the template at view time and renders it in a sandboxed iframe.

Processing progress is pushed to the browser over WebSockets (Socket.IO), so uploads and generation show live status.

## Requirements

- Python 3.8+
- An Anthropic API key

## Setup

Clone and enter the project:

```bash
git clone https://github.com/MaLoskins/DynaDash.git
cd DynaDash
```

Create a virtual environment and install dependencies:

```bash
python -m venv venv
# Windows
venv\Scripts\activate
# macOS / Linux
source venv/bin/activate

pip install -r requirements.txt
```

Create a `.env` file (copy the example and edit it):

```bash
cp .env.example .env
```

At minimum, set your API key:

```ini
FLASK_APP=run.py
FLASK_ENV=development
SECRET_KEY=change-me

DYNA_SQLITE_PATH=sqlite:///dynadash.db

HOST=127.0.0.1
PORT=5000

ANTHROPIC_API_KEY=your_key_here
ANTHROPIC_MODEL_NAME=claude-sonnet-5
```

Create the database:

```bash
flask db upgrade
```

If the `migrations/versions/` folder is empty (fresh checkout), generate the initial migration first:

```bash
mkdir -p migrations/versions
flask db migrate -m "Initial migration"
flask db upgrade
```

Run it:

```bash
python run.py
```

Then open http://127.0.0.1:5000.

## Usage

- **Register / log in** from the homepage.
- **Upload** a CSV or JSON file. You'll see a preview and a progress bar while it's processed.
- **Generate a dashboard** from any of your datasets — give it a title and description, and Claude builds it. You're redirected to the result when it's done.
- **View** dashboards in full detail, switch to fullscreen, or download the HTML for offline use.
- **Share** a dashboard with another user; it shows up in their "Shared With Me" list. Sharing is per-object and can be revoked.

## Data model

Four tables:

- **User** — accounts and credentials.
- **Dataset** — an uploaded file and its metadata, owned by a user.
- **Visualisation** — a generated dashboard, belonging to a dataset.
- **Share** — a grant of access from one user to another for a specific dataset or visualisation.

```mermaid
erDiagram
    User ||--o{ Dataset : owns
    Dataset ||--o{ Visualisation : has
    User ||--o{ Share : "grants / receives"
```

## API

A small REST API is available for programmatic access:

```
POST /api/v1/register
POST /api/v1/login
POST /api/v1/logout
GET  /api/v1/user
GET  /api/v1/users

GET  /api/v1/visualisations
GET  /api/v1/shared-visualisations
GET  /api/v1/visualisations/<id>
```

## Tech stack

- **Backend**: Flask, SQLAlchemy, Flask-Login, Flask-Migrate, Flask-SocketIO, Flask-WTF
- **Frontend**: Jinja templates, Tailwind CSS, vanilla JS, Socket.IO client, Chart.js
- **Database**: SQLite (via Alembic migrations)
- **AI**: Anthropic Claude API

## Project layout

```
DynaDash/
├── app/
│   ├── blueprints/          # auth, data, and visual routes
│   ├── services/
│   │   ├── claude_client.py     # talks to the Claude API
│   │   └── data_processor.py    # validates and stores uploads
│   ├── models.py
│   ├── templates/
│   ├── static/
│   └── __init__.py          # app factory
├── migrations/
├── tests/
├── uploads/                 # uploaded datasets
├── config.py
├── requirements.txt
└── run.py
```

## Troubleshooting

**`ModuleNotFoundError: No module named 'flask'`** — activate your virtual environment before installing or running.

**Database migration errors** — delete `migrations/versions/*` (or the whole `migrations/` folder), then re-run `flask db init` (if needed), `flask db migrate`, and `flask db upgrade`.

**Claude API errors** — check that `ANTHROPIC_API_KEY` is set in `.env` and that the key is valid. Note that Sonnet 5 rejects `temperature`/`top_p`/`top_k`; don't add them to the API call.

**File upload errors** — make sure the `uploads/` directory exists and is writable.

**Socket.IO won't connect** — check for an ad-blocker or proxy interfering with WebSocket connections.

## Team

- **Matthew Haskins** — Claude integration & chart renderer
- **Leo Chen** — DB model & SQLite ops
- **Jonas Liu** — REST API & endpoints
- **Ziyue Xu** — security & API gateway

## License

MIT. See [LICENSE](LICENSE).

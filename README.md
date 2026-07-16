# TailorMatch Backend API

## Setup

```bash
cd /home/team/shared/backend
pip install -r requirements.txt
```

## Configuration

Copy `.env.example` to `.env` and configure:

```bash
cp .env.example .env
# Edit .env with your settings
```

Required configuration:
- `ANTHROPIC_API_KEY` — Your Anthropic API key for Claude AI features

## Run

### Development
```bash
uvicorn app.main:app --host 0.0.0.0 --port 3001 --reload
```

### Production
```bash
uvicorn app.main:app --host 0.0.0.0 --port 3001 --workers 4
```

## API Documentation

Once running, visit:
- Swagger UI: http://localhost:3001/docs
- ReDoc: http://localhost:3001/redoc

## API Endpoints

### Health
- `GET /health` — Health check
- `GET /` — API info

### Auth
- `POST /api/auth/register` — Register new user
- `POST /api/auth/login` — Login
- `GET /api/auth/me` — Get current user profile

### Resumes
- `POST /api/resumes/upload` — Upload resume (PDF/DOCX/TXT)
- `GET /api/resumes/` — List user's resumes
- `GET /api/resumes/{id}` — Get resume details
- `POST /api/resumes/tailor` — Tailor resume to job description using AI
- `POST /api/resumes/{id}/parse` — Re-parse resume

### Jobs
- `POST /api/jobs/` — Create job posting
- `GET /api/jobs/` — List jobs
- `GET /api/jobs/{id}` — Get job details
- `PUT /api/jobs/{id}` — Update job
- `DELETE /api/jobs/{id}` — Delete job
- `POST /api/jobs/{id}/extract-keywords` — Extract keywords from JD

### Applications
- `POST /api/applications/` — Submit application
- `GET /api/applications/` — List applications
- `GET /api/applications/{id}` — Get application details
- `PUT /api/applications/{id}/status` — Update application status
- `POST /api/applications/{id}/score` — Re-score application
- `POST /api/applications/rank` — Rank candidates for a job

## Project Structure

```
backend/
├── app/
│   ├── __init__.py
│   ├── main.py          # FastAPI app entry point
│   ├── config.py        # Configuration from env vars
│   ├── database.py      # SQLAlchemy setup + team-db wrapper
│   ├── models/
│   │   ├── __init__.py
│   │   ├── user.py      # User model
│   │   ├── resume.py    # Resume model
│   │   ├── job.py       # Job model
│   │   └── application.py  # Application model
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── health.py    # Health check routes
│   │   ├── auth.py      # Authentication routes
│   │   ├── resumes.py   # Resume CRUD + tailoring
│   │   ├── jobs.py      # Job CRUD + keyword extraction
│   │   └── applications.py  # Application + scoring + ranking
│   ├── services/
│   │   ├── __init__.py
│   │   ├── auth_service.py   # Password hashing, JWT
│   │   ├── resume_parser.py  # PDF/DOCX/TXT parsing
│   │   ├── ai_service.py     # Claude API integration
│   │   └── job_matcher.py    # Candidate ranking engine
│   └── utils/
│       └── __init__.py
├── uploads/             # Uploaded resume files
├── requirements.txt     # Python dependencies
└── README.md           # This file
```
# Praxis · DayTrace

[简体中文](README.md) · [Architecture](docs/system-architecture.md) · [Product design](docs/business-design.md) · [Learning guide](docs/learning-guide.md) · [Roadmap](docs/extension-roadmap.md)

**DayTrace is a self-hosted learning and practice workspace.** Start with an exam syllabus, a job requirement, or a situation you want to handle in English. Turn what you learn into tasks and use the results to decide what to study next.

## Project goals

| Goal | How DayTrace supports it |
| --- | --- |
| Give beginners a starting point | Use a goal, available time, and self-assessment to plan stages, topics, and exercises. Read existing material directly whenever you have it. |
| Measure progress through practice | Use mistakes and mock tests for exams, project deliverables and interview practice for career skills, and quizzes and review for English. |
| Keep what you learn | Connect sources, chapters, exercises, notes, and selected answers in a searchable knowledge base organized by feature and plan. |
| Leave room for new workflows | Add modules with a review and publishing process, a trace of the build, and versioned configuration and records. |

**Learning loop**　Set a goal → Assess your skills → Approve a plan → Study and practice → Test or review the results → Update the next round

## Highlights

1. **Build a knowledge base as you study.** Import a scanned textbook and search its text after OCR. Organize topics, questions, and flashcards by chapter, then archive selected notes or answers. File versions are available for review, and earlier answers flag citations that have become stale.
2. **Choose feedback that fits the goal.** Exam prep emphasizes topics, mistakes, and timed practice. Career development emphasizes skills, projects, and acceptance criteria. English quizzes adapt to recent weak topics and send missed items to the review queue.
3. **Ask a question beside the material you are reading.** Select a Markdown passage to take a note or start a streamed conversation. Grounded answers show citations and follow-up history. Archive a useful answer in the workspace library or the current plan.
4. **Build a working module from a brief.** Describe a project delivery journal, watch the agent inspect components and validate a candidate, and approve the result when it passes review. You can disable the module and review or roll back published releases.
5. **Run AI when you need it and keep material scoped to its workspace.** Reuse existing topic analysis, vocabulary cards, and answers. Request new output on demand and track usage. Editors with access to both spaces can copy a file with independent parsing and version history.

## Core features

| Area | Capabilities |
| --- | --- |
| Today | Track module progress and weekly work. Write and find daily summaries by date. Refresh news and GitHub projects on demand. |
| Exam preparation | Use source material directly, or build a plan and expand chapter-level notes, mind maps, flashcards, and exercises. Review mistakes after mock tests and use the seven-day sprint agent to organize next steps. |
| Career development | Add skills at any stage and combine technical notes, cases, project work, and interview practice. Use job requirements to draft changes to your plan. |
| English learning | Study vocabulary and examples by situation. Import your own audio and transcript, collect new words, and revisit weak topics through adaptive quizzes and the review queue. |
| Healthy living | Organize editorial topics, source cards, citations, and drafts in the current browser. |
| Practice, review, and notes | Work through items due for review and save answers, self-assessments, notes, and questions. |
| Knowledge base | Browse sources by feature and plan, search their text, manage file versions, and copy files between spaces where you can edit. |
| AI Q&A | Ask directly or from selected source text. Stream answers, use browser voice input, and archive selected replies in the knowledge base or the current plan. |
| Jobs and interviews | Refresh and filter public listings, bookmark or import job descriptions, and prepare a learning route around role requirements. |
| Settings and spaces | Manage your profile, providers, and usage. Create or switch personal and team spaces and invite editors or viewers. |

## Extensions

Open **System extensions → Build a knowledge module** and describe what you need. For example, request a project journal with daily entries, an acceptance checklist, and resource links. The requirements, builder, and reviewer roles each handle a step. The builder uses a ReAct loop to inspect the component catalog, validate candidates, and revise its proposal. The page shows tool activity, validation feedback, and model usage.

After validation, preview and approve the module to activate it. You can upgrade, roll back, disable, re-enable, or delete a published module. Available components include dated records, checklists, and resource links. Module records belong to an account and workspace. Use the regular deployment process to update application source, dependencies, and containers. [Architecture](docs/system-architecture.md#模型工具和-agent) · [Roadmap](docs/extension-roadmap.md)

## Three ways to get started

| What you want to do | Where to start | What you get after one round |
| --- | --- | --- |
| Prepare for an exam | Create an exam goal and import a textbook or syllabus. Read one chapter and finish its exercises. | Chapter notes, flashcards, and weak topics to revisit or test under time limits. |
| Learn a skill for a target role | Import a job description or add a skill directly to a career plan. Pick a project with a concrete outcome. | A skill plan, reference material, and a practice task you can verify through a deliverable or acceptance criteria. |
| Turn a listening clip into study material | Add your own audio and transcript, save selected words to flashcards, and take a quiz. | Vocabulary cards, listening material to replay, per-question results, and topics to revisit. |

See the [learning guide in Chinese](docs/learning-guide.md) for walkthroughs, verification steps, and troubleshooting.

## DK vocabulary

Open **English learning → Flashcards → DK vocabulary** to study by topic, term format, or source chapter and page. A term can appear under multiple topics. For example, `allergy` appears under both dining and health.

The public source includes 62 sample terms. Use the import panel with an English PDF that has a text layer, a TXT word list, or a JSON file. The PDF importer links entries to source chapters and pages when it can read the table of contents. JSON entries can include `word`, `pages`, and `categories`. For self-hosting, you can also place a personal word list at `web/src/data/dk-words.local.json` and rebuild the frontend. Plain word lists use the built-in topic and term-format rules.

## Installation and first start

Install Docker Desktop or Docker Engine with Compose v2, Python 3.12, and uv. Frontend development also requires Node.js 22 and pnpm 9. Run the PowerShell commands from the repository root.

### 1. Create local configuration

Copy the templates on a fresh installation. Reuse your current configuration when updating an existing instance.

```powershell
Copy-Item .env.example .env
Copy-Item backend/.env.example backend/.env
Copy-Item deploy/.env.infrastructure.example deploy/.env.infrastructure
```

| File | Values to set |
| --- | --- |
| `.env` | `POSTGRES_ADMIN_PASSWORD` for the database administrator |
| `backend/.env` | The same administrator password for `MIGRATION_DB_PASSWORD`, plus a separate `DB_PASSWORD` for the application |
| `deploy/.env.infrastructure` | Replace the sample `MINIO_ACCESS_KEY` and `MINIO_SECRET_KEY` |

Files are stored under `backend/var/objects` by default. To use MinIO, create the bucket configured in `MINIO_BUCKET`, set `OBJECT_BACKEND=minio` in `backend/.env`, and supply matching MinIO credentials. Migrate and verify existing files before switching an established instance. [Storage and deployment](docs/system-architecture.md#部署与故障处理)

### 2. Initialize the database and local access

```powershell
docker compose up -d --wait postgres
Push-Location backend
uv sync --locked
uv run alembic upgrade head
uv run python -m scripts.bootstrap_personal --email learner@example.test
uv run python -c "import secrets; print(secrets.token_urlsafe(32))"
Pop-Location
```

Add the returned `user_id` and generated token to `backend/.env` as `LOCAL_USER_ID` and `LOCAL_ACCESS_TOKEN`. Reuse your database and local identity on an existing installation.

### 3. Start and sign in

```powershell
Push-Location backend
uv run python -m scripts.prepare_runtime
Pop-Location
$praxisCompose = @(
  '--env-file', '.env',
  '--env-file', 'deploy/.env.runtime',
  '--env-file', 'deploy/.env.infrastructure',
  '-f', 'compose.yaml',
  '-f', 'deploy/compose.v0.yaml',
  '-f', 'compose.infrastructure.yaml',
  '-f', 'compose.celery.yaml'
)
docker compose @praxisCompose up -d --build --wait
docker compose @praxisCompose ps
Invoke-RestMethod http://127.0.0.1:8000/api/health/ready
```

Sign in with your local access token or register an email and password. The bootstrapped account uses the local token. Use a different email to try account registration. Set your profile and weekly availability in **Personal settings**. Define `$praxisCompose` again when running operations commands in a new terminal. [Open DayTrace](http://127.0.0.1:8000)

| Service | Local address or purpose |
| --- | --- |
| Web / Nginx | Port `8000` for the app and same-origin API proxy |
| FastAPI | Port `8090` for the application API and health checks |
| PostgreSQL / pgvector | Port `5432` for accounts, plans, indexes, and vectors |
| Celery Worker, Beat / Redis | Workers process documents and AI jobs, Beat schedules jobs, and Redis handles delivery and shared caching. |
| MinIO | Port `9101` for the optional object-storage console |
| Prometheus / Grafana / Jaeger | Ports `9090`, `3001`, and `16686` for metrics, dashboards, and request traces |

### 4. Configure models (optional)

Daily logs, imports, keyword search, and built-in practice work without a provider. AI answers, generation, and module building use a chat model. Semantic search uses a separate embedding model.

- Set `AI_BASE_URL`, `AI_MODEL`, and `AI_API_KEY` in `backend/.env` to your provider's compatible endpoint, model name, and key. Repeat the startup step after environment changes.
- To save model credentials from the web interface, run the command below in `backend` and store the result as `MODEL_CONFIG_KEY` in `backend/.env`. Restart the services, then save and test the provider under **Personal settings → Model settings**. **Usage analysis** shows requests, tokens, and estimated costs when pricing is configured.

```powershell
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

- For semantic search, set `EMBEDDING_BASE_URL`, `EMBEDDING_API_KEY`, `EMBEDDING_MODEL`, and `EMBEDDING_DIMENSIONS`. The dimension must match the model output. Approve indexing for a document in the knowledge base.

## Everyday workflows

1. **Start a plan.** Open exam preparation or career development, set a target and schedule, and complete a self-assessment. Add material and work through the stages, practice, and review.
2. **Import and read.** Import a public article or upload a file to a plan or the knowledge base. Supported files include TXT, Markdown, PDF, DOCX, and DOC, up to 1 GB per file. Workers attempt Chinese and English OCR on scanned PDFs. Browse Markdown by chapter, select excerpts, edit, and download. Use the file's version history to upload a replacement that becomes active after parsing. For a page that requires sign-in, use the browser clipper in an authorized session.
3. **Ask, archive, and review.** Select text to start Q&A, ask follow-up questions, and archive useful replies in a plan or the workspace library. Open the review queue for due cards and weak topics.
4. **Work with a team.** Create a team and invite members from space management. The recipient accepts using the invited email account. Copy a knowledge document from its row when you can edit both spaces.

## Daily operations

```powershell
docker compose @praxisCompose up -d --wait
docker compose @praxisCompose ps
docker compose @praxisCompose logs --tail 100 api worker beat web
docker compose @praxisCompose stop
```

Run the first command again to start stopped services. Back up the database and source material before updating. After updating the source, start PostgreSQL from the project root with `docker compose @praxisCompose up -d --wait postgres`. From `backend`, run `uv sync --locked`, `uv run alembic upgrade head`, and `uv run python -m scripts.prepare_runtime`. Then run `docker compose @praxisCompose up -d --build --wait` from the project root.

To back up, keep PostgreSQL and your object store running. Stop Web, API, Worker, Beat, and any local development processes that can write data. Run the commands below from `backend`, using a new backup directory each time.

```powershell
uv run python -m scripts.backup create var/backups/first-backup --maintenance-confirmed
uv run python -m scripts.backup verify var/backups/first-backup
```

Keep `.env` files and personal data local. Store your configuration keys separately for recovery. [Backup and restore](docs/learning-guide.md#备份与恢复演练)

| Problem | What to check |
| --- | --- |
| The page or sign-in fails | Check Web and API status and `/api/health/ready`. Verify database migrations and the local access credentials. |
| Imports stay queued | Check processing status and the Worker, Beat, and Redis services and logs. |
| A model request fails | Test the connection in settings and verify the endpoint, model name, quota, and embedding configuration. |

## Development and verification

- Frontend: from `web`, run `pnpm install --frozen-lockfile`, `pnpm typecheck`, and `pnpm build`. The Umi development proxy forwards `/api` to local port 8090.
- From `backend`, run `uv sync --locked`. Regression tests need a dedicated PostgreSQL test database. [Test and runtime instructions](docs/learning-guide.md#测试与回归)
- User workflows and open work are documented in the product design and extension roadmap. [Product design](docs/business-design.md) · [Current backlog](docs/extension-roadmap.md#当前项目待办)

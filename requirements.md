Below is the complete content of **requirements.md**, generated from the provided project documentation (README.md, System_Requeriments.png, MoviePy.txt, techstack.md).

---

```markdown
# AgentTube — Development Requirements Document

This document is the primary development guide for the **AgentTube** application.
It defines the complete development process in **10 incremental steps**. Each step
represents a complete and functional feature and contains:

- Description
- Database
- Backend
- Frontend
- Completion Status

---

## 1. Document Purpose

AgentTube is an AI-powered video editing agent. It automatically edits raw video
footage based on predefined rules, templates, and instructions configured by the
user. The editing process is divided into two main phases: **Pre-Editing** and
**Editing**.

This document instructs an AI coding agent to build the application incrementally
from Step 1 to Step 10. Every step is a complete, functional feature that must be
fully implemented (database, backend, and frontend) before moving to the next step.

---

## 2. Application Overview

AgentTube allows users to:

1. Configure AI agents (provider + model + prompt) that analyze video content and
   interpret editing instructions.
2. Configure **Template Groups** (collections of related templates).
3. Configure **Templates** (pre-edit templates and edit templates) with their
   **resources** (images, videos, audio, prompts) and **effects**.
4. Upload a raw video.
5. Select a template group and process settings for the uploaded video.
6. Run the **Pre-Editing Process**: Whisper transcription, video/audio analysis,
   AI suggestions for cuts, silent segments, filters and transitions; user
   approval; generation of an intermediate pre-edited video.
7. Run the **Editing Process**: AI enhancement analysis, media asset search via
   SerpAPI, generation of editing instructions, user approval, MoviePy video
   processing, and final video rendering.
8. Receive the final video in the **Job Done** step, with preview and download.

The overall user journey is:

**Upload a video → review AI suggestions → approve the edits → receive a finished video.**

---

## 3. Architecture and Technology Stack

The technology stack is fixed. Do not introduce alternative technologies.

### 3.1 Frontend
- **Angular** (standalone components or NgModules; routing required)
- **TypeScript**
- **Angular Material** (UI components, dialogs, forms, snackbars, progress bars)
- **Video.js** (video preview/player)

### 3.2 Backend
- **Python 3.11+**
- **FastAPI**
- **Pydantic** (request/response schemas and validation)
- Standard library `sqlite3` module for the Data Access Layer (no ORM)
- `uvicorn` as the ASGI server

### 3.3 AI & Agent Orchestration
- **LangChain** (chat models, prompt templates, output parsers, optional tools)
- **OpenAI API** and **DeepSeek API**
- **Whisper** (OpenAI Whisper, local transcription)

### 3.4 Video Processing
- **MoviePy v2.x** — use the v2 API documented in MoviePy.txt:
  - `subclipped`, `with_section_cut_out`, `with_start`, `with_end`,
    `with_duration`, `with_speed_scaled`, `concatenate_videoclips`,
    `CompositeVideoClip`, `CompositeAudioClip`, `clips_array`,
    `with_position`, `resized`, `cropped`, `rotated`, `with_opacity`,
    `with_background_color`, `with_layer_index`, `with_audio`, `without_audio`,
    `with_effects`, `vfx.*`, `afx.*`, `write_videofile`, `write_gif`,
    `save_frame`, `preview`, `TextClip`, `ImageClip`, `ColorClip`,
    `AudioFileClip`, `VideoFileClip`.

### 3.5 Database & Storage
- **SQLite** (single database file)
- Project files are stored on disk under a dedicated folder per project.

### 3.6 External Services
- **OpenAI API** — env var `OPENAI_API_KEY`
- **DeepSeek API** — env var `DEEPSEEK_API_KEY`
- **SerpAPI** — env var `SERPAPI_API_KEY`
- **Whisper** — local model, env var `WHISPER_MODEL` (default `base`)
- **ffmpeg** must be installed and available on PATH (required by MoviePy and Whisper)

---

## 4. Global Conventions

### 4.1 API Conventions
- Base URL: `/api`
- Request/response bodies use **JSON with camelCase** property names.
- Database columns use **snake_case**.
- Dates are ISO-8601 strings.
- Standard success envelope:

```json
{ "data": { ... } }
```

- Standard list envelope:

```json
{ "data": [ ... ] }
```

- Standard error envelope:

```json
{ "error": { "code": "ERROR_CODE", "message": "Human readable message" } }
```

- HTTP status codes:
  - `200` success
  - `201` created
  - `400` validation error
  - `404` resource not found
  - `409` conflict (duplicate name, resource in use)
  - `422` unprocessable content (unreadable file, invalid upload)
  - `500` unexpected server error

### 4.2 Database Conventions
- SQLite database file: `data/agenttube.db`
- Foreign keys enabled on every connection: `PRAGMA foreign_keys = ON`
- Booleans stored as INTEGER `0` / `1`
- `created_at` and `updated_at` stored as ISO-8601 text timestamps
- Every table uses `id INTEGER PRIMARY KEY AUTOINCREMENT`
- Indexes are created for all foreign keys and commonly filtered columns.

### 4.3 Project Folder Structure (on disk)

```
data/
  projects/
    {projectId}/
      source/         # original uploaded video + poster image
      processed/      # intermediate videos (pre-edit output, edit output)
      assets/         # downloaded media assets (images, videos, audio)
      transcripts/    # Whisper transcription files (txt and json)
      exports/        # final rendered video
      temp/           # temporary files per job; cleaned after each job
```

### 4.4 Background Processing
Long-running operations (transcription, AI analysis, MoviePy rendering) run as
background jobs. Use FastAPI `BackgroundTasks` or a `threading.Thread` worker that
updates the `tblJob` table. The frontend polls job status endpoints every 2 seconds.

### 4.5 Error Handling
- Backend returns structured `{ "error": { ... } }` responses.
- Background jobs record errors in `tblJob.error` and set `status = 'ERROR'`.
- Frontend displays errors using Angular Material snackbars and inline messages.
- MoviePy clips must always be closed (`clip.close()` or `with` block) in a
  `finally` block to release file locks.

---

## 5. Database Schema Reference (Full)

The final application uses the following tables. Each step creates the tables it
needs; this section is the complete reference.

### 5.1 tblProject
Stores one row per project/job.

| Column               | Type    | Constraints / Notes                                   |
|----------------------|---------|-------------------------------------------------------|
| id                   | INTEGER | PRIMARY KEY AUTOINCREMENT                             |
| name                 | TEXT    | NOT NULL                                              |
| source_file          | TEXT    | NULL; path to current source video (uploaded/generated)|
| folder_path          | TEXT    | NOT NULL; absolute project folder path                |
| original_file_name   | TEXT    | NULL; original uploaded file name                     |
| file_size            | INTEGER | NULL; uploaded file size in bytes                     |
| poster_path          | TEXT    | NULL; thumbnail/poster image path                     |
| step                 | INTEGER | NOT NULL DEFAULT 0; 0=upload, 1=pre-edit done, 2=edit done, 3=job done |
| status               | TEXT    | NOT NULL DEFAULT 'CREATED'                            |
| agent_id             | INTEGER | NULL; FK → tblAgent(id) ON DELETE SET NULL            |
| group_template_id    | INTEGER | NULL; FK → tblGroupTemplate(id) ON DELETE SET NULL    |
| output_width         | INTEGER | NULL; final output width in pixels                    |
| output_height        | INTEGER | NULL; final output height in pixels                   |
| keep_audio           | INTEGER | NOT NULL DEFAULT 1; 0/1 boolean                       |
| export_fps           | INTEGER | NOT NULL DEFAULT 24                                   |
| export_codec         | TEXT    | NOT NULL DEFAULT 'libx264'                            |
| export_audio_codec   | TEXT    | NOT NULL DEFAULT 'aac'                                |
| export_bitrate       | TEXT    | NULL; e.g. '2000k'                                    |
| duration             | REAL    | NULL; source video duration in seconds                |
| width                | INTEGER | NULL; source video width                              |
| height               | INTEGER | NULL; source video height                             |
| fps                  | REAL    | NULL; source video fps                                |
| created_at           | TEXT    | NOT NULL                                              |
| updated_at           | TEXT    | NOT NULL                                              |

Indexes: `idx_project_step` on (step), `idx_project_status` on (status).

`status` values used across the workflow:
`CREATED`, `UPLOADED`, `SETTINGS_SAVED`, `PRE_EDIT_ANALYZING`,
`PRE_EDIT_REVIEW`, `PRE_EDIT_RENDERING`, `PRE_EDIT_DONE`, `EDIT_ANALYZING`,
`EDIT_REVIEW`, `EDIT_RENDERING`, `DONE`, `ERROR`.

### 5.2 tblAgent
Stores AI agent configurations.

| Column      | Type    | Constraints / Notes                                        |
|-------------|---------|------------------------------------------------------------|
| id          | INTEGER | PRIMARY KEY AUTOINCREMENT                                  |
| name        | TEXT    | NOT NULL UNIQUE                                            |
| api_vendor  | TEXT    | NOT NULL; CHECK(api_vendor IN ('openai','deepseek'))       |
| model       | TEXT    | NOT NULL; model name, e.g. gpt-6.3-astra, deepseek-v4-pro |
| effort      | TEXT    | NOT NULL DEFAULT ''; reasoning effort, empty = provider default |
| prompt      | TEXT    | NOT NULL DEFAULT ''; system/base prompt                    |
| created_at  | TEXT    | NOT NULL                                                   |
| updated_at  | TEXT    | NOT NULL                                                   |

### 5.3 tblGroupTemplate
Stores template groups.

| Column      | Type    | Constraints / Notes                |
|-------------|---------|------------------------------------|
| id          | INTEGER | PRIMARY KEY AUTOINCREMENT          |
| name        | TEXT    | NOT NULL UNIQUE                    |
| description | TEXT    | NULL                               |
| created_at  | TEXT    | NOT NULL                           |
| updated_at  | TEXT    | NOT NULL                           |

### 5.4 tblGroupTemplateItem
Stores which templates belong to which group (many-to-many junction).

| Column             | Type    | Constraints / Notes                                       |
|--------------------|---------|-----------------------------------------------------------|
| id                 | INTEGER | PRIMARY KEY AUTOINCREMENT                                 |
| group_template_id  | INTEGER | NOT NULL; FK → tblGroupTemplate(id) ON DELETE CASCADE     |
| template_id        | INTEGER | NOT NULL; FK → tblTemplate(id) ON DELETE CASCADE          |
| sort_order         | INTEGER | NOT NULL DEFAULT 0                                        |
| created_at         | TEXT    | NOT NULL                                                  |

Unique constraint: `UNIQUE(group_template_id, template_id)`.
Index: `idx_group_item_group` on (group_template_id).

Note: the FK to `tblTemplate` is finalized in Step 4 (Step 4 adds the FK by
rebuilding the table if necessary).

### 5.5 tblTemplate
Stores pre-edit (type 1) and edit (type 2) templates.

| Column       | Type    | Constraints / Notes                                        |
|--------------|---------|------------------------------------------------------------|
| id           | INTEGER | PRIMARY KEY AUTOINCREMENT                                  |
| project_id   | INTEGER | NULL; FK → tblProject(id) ON DELETE CASCADE. NULL for global config templates; set for project-specific generated templates |
| name         | TEXT    | NOT NULL                                                   |
| type         | INTEGER | NOT NULL; CHECK(type IN (1,2)); 1=pre-editing, 2=editing   |
| duration     | REAL    | NULL; duration in seconds                                  |
| prompt       | TEXT    | NOT NULL DEFAULT ''; instruction the AI uses                |
| transparency | INTEGER | NOT NULL DEFAULT 100; CHECK(transparency BETWEEN 0 AND 100)|
| size_x       | INTEGER | NULL; width in pixels                                      |
| size_y       | INTEGER | NULL; height in pixels                                     |
| keep_audio   | INTEGER | NULL; 0/1 boolean; NULL = not set (agent decides)          |
| cut_video    | INTEGER | NULL; 0/1 boolean (1 = cut the video, 0 = keep it); NULL = not set (agent decides) |
| created_at   | TEXT    | NOT NULL                                                   |
| updated_at   | TEXT    | NOT NULL                                                   |

Index: `idx_template_type` on (type), `idx_template_project` on (project_id).

### 5.6 tblTemplateResource
Stores resources attached to a template.

| Column      | Type    | Constraints / Notes                                           |
|-------------|---------|---------------------------------------------------------------|
| id          | INTEGER | PRIMARY KEY AUTOINCREMENT                                     |
| template_id | INTEGER | NOT NULL; FK → tblTemplate(id) ON DELETE CASCADE              |
| type        | TEXT    | NOT NULL; CHECK(type IN ('IMAGE','VIDEO','AUDIO','PROMPT_VIDEO','PROMPT_AUDIO')) |
| prompt      | TEXT    | NULL; search/generation prompt for PROMPT_VIDEO / PROMPT_AUDIO |
| file_path   | TEXT    | NULL; uploaded file path or URL for IMAGE/VIDEO/AUDIO          |
| size_x      | INTEGER | NULL; display width in pixels                                  |
| size_y      | INTEGER | NULL; display height in pixels                                 |
| position_x  | REAL    | NULL; X position (pixels or 0..1 relative)                     |
| position_y  | REAL    | NULL; Y position (pixels or 0..1 relative)                     |
| sort_order  | INTEGER | NULL; display ordering; NULL = not set                         |
| time_ini    | TEXT    | NULL; timestamp where the resource starts appearing (MM:SS)     |
| created_at  | TEXT    | NOT NULL                                                       |
| updated_at  | TEXT    | NOT NULL                                                       |

Index: `idx_resource_template` on (template_id).

### 5.7 tblTemplateEffects
Stores effects applied to a template.

| Column          | Type    | Constraints / Notes                              |
|-----------------|---------|--------------------------------------------------|
| id              | INTEGER | PRIMARY KEY AUTOINCREMENT                        |
| template_id     | INTEGER | NOT NULL; FK → tblTemplate(id) ON DELETE CASCADE |
| effect_name     | TEXT    | NOT NULL; uppercase name, e.g. EFFECT_ZOOM       |
| parameter_1     | TEXT    | NULL                                             |
| parameter_2     | TEXT    | NULL                                             |
| parameter_3     | TEXT    | NULL                                             |
| parameter_4     | TEXT    | NULL                                             |
| created_at      | TEXT    | NOT NULL                                         |

Index: `idx_template_effects_template` on (template_id).

### 5.8 tblResourceEffects
Stores effects applied to a template resource.

| Column                | Type    | Constraints / Notes                                      |
|-----------------------|---------|----------------------------------------------------------|
| id                    | INTEGER | PRIMARY KEY AUTOINCREMENT                                |
| template_resource_id  | INTEGER | NOT NULL; FK → tblTemplateResource(id) ON DELETE CASCADE |
| effect_name           | TEXT    | NOT NULL; uppercase name                                 |
| parameter_1           | TEXT    | NULL                                                     |
| parameter_2           | TEXT    | NULL                                                     |
| parameter_3           | TEXT    | NULL                                                     |
| parameter_4           | TEXT    | NULL                                                     |
| created_at            | TEXT    | NOT NULL                                                 |

Index: `idx_resource_effects_resource` on (template_resource_id).

### 5.9 tblProjectTemplate
Stores the templates selected/used by a project, with approval state.

| Column      | Type    | Constraints / Notes                                         |
|-------------|---------|-------------------------------------------------------------|
| id          | INTEGER | PRIMARY KEY AUTOINCREMENT                                   |
| project_id  | INTEGER | NOT NULL; FK → tblProject(id) ON DELETE CASCADE             |
| template_id | INTEGER | NOT NULL; FK → tblTemplate(id) ON DELETE CASCADE            |
| phase       | INTEGER | NOT NULL; 1=pre-editing, 2=editing (copied from template.type)|
| approved    | INTEGER | NOT NULL DEFAULT 0; 0/1 boolean                             |
| removed     | INTEGER | NOT NULL DEFAULT 0; 0/1 boolean                             |
| sort_order  | INTEGER | NOT NULL DEFAULT 0                                          |
| created_at  | TEXT    | NOT NULL                                                    |

Unique constraint: `UNIQUE(project_id, template_id)`.
Index: `idx_project_template_project` on (project_id).

### 5.10 tblProjectSegment
Stores pre-editing analysis segments and their review state.

| Column         | Type    | Constraints / Notes                                          |
|----------------|---------|--------------------------------------------------------------|
| id             | INTEGER | PRIMARY KEY AUTOINCREMENT                                    |
| project_id     | INTEGER | NOT NULL; FK → tblProject(id) ON DELETE CASCADE              |
| start_time     | REAL    | NOT NULL; seconds                                            |
| end_time       | REAL    | NOT NULL; seconds                                            |
| transcription  | TEXT    | NULL; segment transcription text                             |
| suggestion     | TEXT    | NULL; AI suggestion text                                     |
| action_type    | TEXT    | NULL; KEEP, CUT, TRANSITION, FILTER, EFFECT                  |
| template_id    | INTEGER | NULL; FK → tblTemplate(id) ON DELETE SET NULL                |
| approved       | INTEGER | NOT NULL DEFAULT 0                                           |
| removed        | INTEGER | NOT NULL DEFAULT 0                                           |
| sort_order     | INTEGER | NOT NULL DEFAULT 0                                           |
| created_at     | TEXT    | NOT NULL                                                     |

Index: `idx_segment_project` on (project_id).

### 5.11 tblJob
Stores background job state for long-running operations.

| Column      | Type    | Constraints / Notes                                              |
|-------------|---------|------------------------------------------------------------------|
| id          | INTEGER | PRIMARY KEY AUTOINCREMENT                                        |
| project_id  | INTEGER | NOT NULL; FK → tblProject(id) ON DELETE CASCADE                  |
| job_type    | TEXT    | NOT NULL; CHECK(job_type IN ('PRE_EDIT_ANALYSIS','PRE_EDIT_RENDER','EDIT_ANALYSIS','EDIT_RENDER')) |
| status      | TEXT    | NOT NULL DEFAULT 'PENDING'; PENDING, RUNNING, SUCCESS, ERROR     |
| progress    | INTEGER | NOT NULL DEFAULT 0; 0..100                                       |
| message     | TEXT    | NULL; human readable progress message                            |
| error       | TEXT    | NULL; error details on failure                                   |
| started_at  | TEXT    | NULL                                                             |
| finished_at | TEXT    | NULL                                                             |
| created_at  | TEXT    | NOT NULL                                                         |
| updated_at  | TEXT    | NOT NULL                                                         |

Index: `idx_job_project` on (project_id).

---

## 6. Effect Catalog Reference (MoviePy)

The effects catalog is defined in `app/effects/list_effects.py` and exposed via
`GET /api/effects`. Effects are stored in `tblTemplateEffects` and
`tblResourceEffects` using their uppercase `effect_name` and up to four text
parameters (`parameter_1` .. `parameter_4`).

### 6.1 Required Core Effects

| name                      | Label                | Target | Parameters (in order)                                                             | MoviePy v2 implementation |
|---------------------------|----------------------|--------|------------------------------------------------------------------------------------|----------------------------|
| EFFECT_ZOOM               | Zoom                 | video  | 1: start_scale (number, default 1.0); 2: end_scale (number, default 1.2); 3: duration (number, default 6) | Custom effect: scale frames over time from start_scale to end_scale using image resizing |
| EFFECT_SCROLL             | Transparency/Scroll  | video  | 1: start_x px (default 0); 2: end_x px (default 500); 3: start_y px (default 0); 4: end_y px (default 0) | Custom effect: pan the visible area over the clip duration |
| EFFECT_BLACK_WHITE        | Black & White        | video  | 1: intensity 0..100 (default 100)                                                 | `vfx.BlackAndWhite()`; intensity < 100 blends original with B&W frame |
| EFFECT_LUMINOSITY_CONTRAST| Luminosity & Contrast| video  | 1: luminosity (number, default 0); 2: contrast (number, default 20)               | `vfx.LumContrast(lum, contrast)` |
| EFFECT_FADE_IN            | Fade In              | video  | 1: duration (number, default 2); 2: color hex (default #000000)                   | `vfx.FadeIn(duration, initial_color=color)` |
| EFFECT_FADE_OUT           | Fade Out             | video  | 1: duration (number, default 2); 2: color hex (default #000000)                   | `vfx.FadeOut(duration, final_color=color)` |
| EFFECT_CROSSFADE_IN       | Cross Fade In        | video  | 1: duration (number, default 1.5)                                                 | `vfx.CrossFadeIn(duration)` |
| EFFECT_CROSSFADE_OUT      | Cross Fade Out       | video  | 1: duration (number, default 1.5)                                                 | `vfx.CrossFadeOut(duration)` |
| EFFECT_SLIDE_IN           | Slide In             | video  | 1: duration (number, default 1); 2: side (select: left, right, top, bottom; default left) | `vfx.SlideIn(duration, side)` |
| EFFECT_SLIDE_OUT          | Slide Out            | video  | 1: duration (number, default 1); 2: side (select; default right)                  | `vfx.SlideOut(duration, side)` |
| EFFECT_BLINK              | Blink                | video  | 1: on_duration (number, default 0.5); 2: off_duration (number, default 0.5)       | `vfx.Blink(duration_on, duration_off)` |
| EFFECT_ACCELERATE         | Accelerate           | video  | 1: factor (number > 1, default 2.0)                                               | `clip.with_speed_scaled(factor)` |
| EFFECT_DECELERATE         | Decelerate           | video  | 1: factor (0 < factor < 1, default 0.5)                                           | `clip.with_speed_scaled(factor)` |
| EFFECT_VOLUME             | Volume               | audio  | 1: percent 0..100 (default 100)                                                   | `afx.MultiplyVolume(percent / 100)` or `clip.with_volume_scaled(percent / 100)` |
| EFFECT_AUDIO_FADE_IN      | Audio Fade In        | audio  | 1: duration (number, default 1)                                                   | `afx.AudioFadeIn(duration)` |
| EFFECT_AUDIO_FADE_OUT     | Audio Fade Out       | audio  | 1: duration (number, default 3)                                                   | `afx.AudioFadeOut(duration)` |

### 6.2 Additional Supported Effects (documented MoviePy capabilities)

These effects are also available in the catalog and can be added by the user:

- `EFFECT_RESIZE` → `vfx.Resize(scale_at)` with a callable scale (parameter 1: start scale, default 1.0; parameter 2: end scale, default 1.2; parameter 3: duration in seconds, default 0 = the whole clip duration); animates the clip's own dimensions (frames and mask) from start to end scale, e.g. `1.0` → `1.2` = 20% bigger or `1.0` → `0.8` = 20% smaller across a 6 s resource; the renderer keeps the clip centred on its configured box, so the image really grows/shrinks instead of being cropped inside a fixed frame like `EFFECT_ZOOM`
- `EFFECT_MIRROR_X` → `vfx.MirrorX()`
- `EFFECT_MIRROR_Y` → `vfx.MirrorY()`
- `EFFECT_MARGIN` → `vfx.Margin(size)` (parameter 1: size)
- `EFFECT_FREEZE` → `vfx.Freeze(t)` (parameter 1: time)
- `EFFECT_TIME_MIRROR` → `vfx.TimeMirror()`
- `EFFECT_CUT_VIDEO` → `clip.with_section_cut_out(timeIni, timeEnd)` (parameter 1: timeIni seconds, default 0; parameter 2: timeEnd seconds, default 5, must be greater than timeIni; cuts that section out of the clip and returns the rest; timeEnd is clamped to the clip duration)
- `EFFECT_GAMMA` → `vfx.GammaCorrection(gamma)` (parameter 1: gamma)
- `EFFECT_INVERT_COLORS` → `vfx.InvertColors()`
- `EFFECT_MULTIPLY_COLOR` → `vfx.MultiplyColor(factor)` (parameter 1: factor)
- `EFFECT_PAINTING` → `vfx.Painting()`
- `EFFECT_AUDIO_LOOP` → `afx.AudioLoop(n_loops)` (parameter 1: loops)
- `EFFECT_AUDIO_NORMALIZE` → `afx.AudioNormalize()`
- `EFFECT_MASK_COLOR` → `vfx.MaskColor(color)` (parameter 1: color, parameter 2: threshold)

---

## 7. Development Progress Tracking and Agent Continuity

The application is developed by an AI coding agent in multiple sessions. The
following rules MUST be followed:

1. The agent MUST read this requirements document before starting any development
   session.
2. The agent MUST identify the first step whose status is `STATUS: NOT DONE`.
3. The agent MUST implement only that step.
4. The agent MUST complete all database, backend, and frontend requirements
   associated with the current step.
5. The agent MUST NOT skip steps or begin implementing future steps prematurely.
6. After completing the current step, the agent MUST update its status in this
   document from `STATUS: NOT DONE` to `STATUS: DONE`.
7. The agent MUST stop immediately after completing the current step.
8. When the agent starts a new session, it MUST read the updated requirements
   document and resume from the first step marked `STATUS: NOT DONE`.
9. Previously completed steps MUST NOT be reimplemented unless modifications are
   explicitly necessary for the current feature.
10. The implementation MUST preserve compatibility with the existing architecture
    and previously completed features.

Example:
- If Step 1 is `DONE` and Steps 2-10 are `NOT DONE`, start with Step 2.
- If Steps 1-4 are `DONE`, start with Step 5.

---

## 8. Step Dependencies Overview

| Step | Feature                          | Depends on                                    |
|------|----------------------------------|-----------------------------------------------|
| 1    | Application Startup / Main workflow | — (foundation)                               |
| 2    | Agent Configuration              | Step 1                                        |
| 3    | Template Group Configuration     | Step 1, Step 2 (navigation)                   |
| 4    | Template Configuration           | Step 3 (groups exist)                         |
| 5    | Effects Configuration            | Step 4 (templates/resources exist)            |
| 6    | Upload File                      | Step 1 (project/folders), MoviePy available   |
| 7    | Select a Template Group + Settings | Steps 3, 4, 5, 6                            |
| 8    | Pre-Editing Process              | Steps 2, 4, 5, 6, 7                           |
| 9    | Editing Process                  | Steps 2, 4, 5, 8                              |
| 10   | Job Done                         | Step 9                                        |

---

## 9. Application Development Steps

---

# 1. MAIN WORK FLOW

---

## Step 1. Application Startup

### Description

This step establishes the initial application structure and implements the main
workflow described in README.md and System_Requeriments.png.

Purpose:
- Create the Angular frontend application and FastAPI backend application.
- Initialize the SQLite database and the `tblProject` table.
- Implement the main workflow shell: the user can start a new project, create its
  folder on disk, and see the workflow steps (Upload File, Select Template Group,
  Process Settings, Pre-Editing, Editing, Job Done).
- Implement the Recent Projects list (job history) that shows previously created
  projects and their current workflow step.
- Provide navigation that routes a project to its current workflow stage based on
  the `step` field.

Business rules:
- A project is created with a required non-empty name.
- Creating a project creates its folder structure on disk
  (`source`, `processed`, `assets`, `transcripts`, `exports`, `temp`).
- New projects start with `step = 0` and `status = 'CREATED'`.
- Recent Projects are ordered by `updated_at` descending.
- The main workflow screen is named `main-component`. The component that starts
  the process is named `start-component`. The workflow shell is named
  `view-work-component`.

### Database

Create the database initialization module and the `tblProject` table with the
full schema defined in section 5.1.

Requirements:
- `app/database.py` must:
  - Open/close SQLite connections to `data/agenttube.db`.
  - Run `PRAGMA foreign_keys = ON`.
  - Provide `init_db()` that creates all tables defined so far.
  - Provide `get_db()` dependency/context manager for request-scoped connections.
  - Provide a simple migration mechanism (a `schema_version` table and ordered
    migration scripts) so later steps can add tables and columns idempotently.
- Create `tblProject` exactly as defined in section 5.1.
- Create indexes `idx_project_step` and `idx_project_status`.
- Database operations required: insert project, select project by id, select all
  projects ordered by `updated_at` desc, update project fields, delete project
  (optional).

### Backend

Create the FastAPI application skeleton.

Files and responsibilities:
- `app/main.py` — FastAPI app, CORS middleware allowing the Angular dev server
  (e.g. `http://localhost:4200`), includes all routers, calls `init_db()` on
  startup.
- `app/config.py` — loads environment variables (database path, API keys, Whisper
  model, upload limits). Uses a `.env` file with fallback defaults.
- `app/database.py` — as described above.
- `app/models/project.py` — Pydantic schemas:
  - `ProjectCreate { name: str }`
  - `ProjectUpdate { name?: str, step?: int, status?: str }`
  - `ProjectRead` (all project fields)
- `app/dal/project_dal.py` — Data Access Layer:
  - `create(project)`
  - `get_by_id(project_id)`
  - `list_all()` (ordered by updated_at desc)
  - `update(project_id, fields)`
  - `delete(project_id)`
- `app/services/storage_service.py`:
  - `create_project_folder(project_id) -> str` — creates the folder structure and
    returns the project folder path.
  - `ensure_folders(project_id)` — idempotent folder creation.
- `app/routers/health.py`:
  - `GET /api/health` → `{ "status": "ok", "database": "connected" }`
- `app/routers/projects.py`:
  - `GET /api/projects` → list of projects (id, name, step, status, updatedAt,
    posterPath, sourceFile).
  - `POST /api/projects` — validates name non-empty; creates folder; inserts row;
    returns `ProjectRead` with 201.
  - `GET /api/projects/{projectId}` — returns project or 404.
  - `PUT /api/projects/{projectId}` — updates allowed fields; refreshes
    `updated_at`.
  - `DELETE /api/projects/{projectId}` — optional; deletes row and project folder
    (guard against path traversal).

Error handling:
- Missing project → 404 `PROJECT_NOT_FOUND`.
- Empty name → 400 `VALIDATION_ERROR`.
- Folder creation failure → 500 `STORAGE_ERROR`.

### Frontend

Create the Angular application with Angular Material and routing.

Files and responsibilities:
- `app.routes.ts` / `app.module.ts` — routing configuration:
  - `/` → `MainComponent`
  - `/project/new` → `StartComponent`
  - `/project/:id` → `ViewWorkComponent` (workflow shell)
- `core/models/project.ts` — `Project` interface matching `ProjectRead`.
- `core/services/api.service.ts` — HTTP wrapper that adds `/api` base URL, parses
  the `{ data }` envelope, and handles errors.
- `core/services/notification.service.ts` — Angular Material snackbar wrapper for
  success/error messages.
- `features/main/main.component.ts` (`main-component`):
  - Displays the AgentTube logo/title.
  - Shows a "Start New Project" button that navigates to `/project/new`.
  - Shows the Recent Projects list (name, status, step label, updated date).
  - Clicking a recent project navigates to `/project/:id`.
- `features/start/start.component.ts` (`start-component`):
  - Form with a required project name field.
  - Calls `POST /api/projects`.
  - On success navigates to `/project/:id`.
  - Shows validation error when name is empty.
- `features/recent-projects/recent-projects.component.ts`:
  - Renders the Recent Projects list from `GET /api/projects`.
  - Loading state and empty state.
- `features/view-work/view-work.component.ts` (`view-work-component`):
  - Workflow shell with an Angular Material stepper:
    1. Upload File
    2. Select Template Group
    3. Process Settings
    4. Pre-Editing Process
    5. Editing Process
    6. Job Done
  - Reads the project from `GET /api/projects/:id` and highlights the current
    step based on `project.step` / `project.status`.
  - Renders placeholder content for steps not yet implemented (Steps 6-10).
  - Back/Next buttons are present but disabled for unimplemented steps.
- Services: `ProjectService` with `list()`, `create(name)`, `getById(id)`,
  `update(id, fields)`.
- Loading states and error handling via snackbar for all HTTP calls.

### Completion Status

STATUS: DONE

---

# 2. CONFIGURATION WORK FLOW

---

## Step 2. Agent Configuration

### Description

Implement the **Agents** and **Agents - Configuration** components under the
CONFIGURATION WORK FLOW.

Purpose:
- Allow users to create, view, edit, and delete AI agents.
- Each agent selects an AI provider (`openai` or `deepseek`) and a model, and
  stores a system prompt.
- Agents are used later by the Pre-Editing and Editing processes to analyze video
  content and generate editing instructions.

Business rules:
- Agent name is required and unique.
- `apiVendor` must be one of `openai` or `deepseek`.
- Model is required; the UI offers suggested models but allows custom model names.
- Effort (`effort`) is the reasoning effort requested from the provider
  (`none`/`low`/`medium`/`high`/`xhigh`/`max`, depending on the model). It
  cascades from the provider to the model: the UI lists the efforts declared for
  the selected model. An empty value means "use the provider default" and keeps
  rows created before this column existed valid.
- The prompt is optional and defaults to an empty string.
- Deleting an agent that is referenced by a project sets the project's
  `agent_id` to NULL (do not cascade-delete projects).
- API keys are never stored in the database; they are read from the backend
  environment (`OPENAI_API_KEY`, `DEEPSEEK_API_KEY`).

Dependencies:
- Step 1 (backend and frontend skeletons, main navigation).

### Database

Create `tblAgent` exactly as defined in section 5.2.

Requirements:
- Migration creates `tblAgent`.
- Unique index on `name`.
- Index on `api_vendor`.
- Database operations: insert, select by id, select all, update, delete,
  check name uniqueness.

### Backend

Files and responsibilities:
- `app/models/agent.py` — Pydantic schemas:
  - `AgentCreate { name: str, apiVendor: Literal['openai','deepseek'], model: str, effort: str = '', prompt: str = '' }`
  - `AgentUpdate` (all optional)
  - `AgentRead { id, name, apiVendor, model, effort, prompt, createdAt, updatedAt }`
- `app/dal/agent_dal.py` — CRUD for `tblAgent`; raise duplicate error on unique
  name conflict.
- `app/routers/agents.py`:
  - `GET /api/agents` → list all agents.
  - `POST /api/agents` → create agent; 409 `AGENT_NAME_EXISTS` on duplicate name;
    400 `VALIDATION_ERROR` for invalid vendor/model/effort.
  - `GET /api/agents/{agentId}` → agent or 404.
  - `PUT /api/agents/{agentId}` → update agent; same validations.
  - `DELETE /api/agents/{agentId}` → delete agent (projects keep `agent_id` NULL
    via FK `ON DELETE SET NULL`).
  - `GET /api/agents/providers` → provider catalog (provider → models → efforts):
    ```json
    { "data": [
        { "value": "openai", "label": "OpenAI",
          "efforts": ["none", "low", "medium", "high", "xhigh", "max"],
          "models": [
            { "value": "gpt-6.3-astra", "label": "GPT-6.3 Astra",
              "efforts": ["low", "medium", "high", "xhigh", "max"], "defaultEffort": "medium" },
            { "value": "gpt-6.2-sol", "label": "GPT-6.2 Sol",
              "efforts": ["low", "medium", "high", "xhigh", "max"], "defaultEffort": "medium" },
            { "value": "gpt-6.1-terra", "label": "GPT-6.1 Terra",
              "efforts": ["none", "low", "medium", "high", "xhigh", "max"], "defaultEffort": "medium" },
            { "value": "gpt-6-luna", "label": "GPT-6 Luna",
              "efforts": ["none", "low", "medium", "high", "xhigh", "max"], "defaultEffort": "medium" }
          ] },
        { "value": "deepseek", "label": "DeepSeek",
          "efforts": ["none", "low", "high", "max"],
          "models": [
            { "value": "deepseek-flash", "label": "DeepSeek Flash",
              "efforts": ["none", "low", "high", "max"], "defaultEffort": "high" },
            { "value": "deepseek-v4-pro", "label": "DeepSeek V4 Pro",
              "efforts": ["none", "low", "high", "max"], "defaultEffort": "high" }
          ] }
    ] }
    ```
    The provider-level `efforts` apply to custom models (any identifier typed by
    the user); `defaultEffort` is stored when the request omits `effort`.
- `app/services/llm_service.py` — LangChain LLM factory:
  - `get_chat_model(vendor: str, model: str, effort: str = '')` returns a LangChain
    chat model:
    - `openai` → `ChatOpenAI(model=model, api_key=OPENAI_API_KEY)` plus
      `reasoning_effort=effort` when `effort` is set.
    - `deepseek` → `ChatDeepSeek(model=model, api_key=DEEPSEEK_API_KEY)`; if
      `langchain-deepseek` is unavailable, use `ChatOpenAI` with
      `base_url="https://api.deepseek.com"` and `DEEPSEEK_API_KEY`. The effort is
      passed as `reasoning_effort` (`low`/`high`/`max`); `effort='none'` disables
      thinking through `extra_body={"thinking": {"type": "disabled"}}`.
  - `build_agent(agent_record, system_prompt)` returns a LangChain Runnable
    (system prompt template + chat model). This factory is reused by Steps 8 and 9
    and forwards `tblAgent.effort` to `get_chat_model`.
  - Raise `LLM_CONFIGURATION_ERROR` when the required API key is missing.

Validation rules:
- `apiVendor` must be `openai` or `deepseek`.
- `model` non-empty string, max 100 characters.
- `effort` max 30 characters; when set it must be one of the efforts declared for
  the provider/model in the catalog.
- `name` non-empty, max 100 characters.
- `prompt` max 10000 characters.

### Frontend

Files and responsibilities:
- `core/models/agent.ts` — `Agent`, `ProviderOption` and `ProviderModelOption`
  interfaces plus `providerLabel()` and `effortLabel()` helpers.
- `core/services/agent.service.ts` — `list()`, `create()`, `update()`, `delete()`,
  `getProviders()`.
- `features/configuration/agents/agents.component.ts` (`agents-component`):
  - Table/list of agents: name, provider badge, model, effort badge, prompt preview.
  - Buttons: Add, Edit, Delete (delete asks for confirmation via Material dialog).
  - Loading state and empty state.
- `features/configuration/agents/agent-form.component.ts`
  (`Agents - Configuration` dialog/form):
  - Fields: Name (required), Provider select (OpenAI/DeepSeek), Model select with
    free-text option, Reasoning effort select, Prompt textarea.
  - Provider → model → effort cascade: choosing a provider lists its models,
    choosing a model lists the efforts it supports and preselects its
    `defaultEffort`. Custom models offer every effort of the provider plus
    "Provider default" (empty value).
  - Client-side validation matching backend rules.
  - Client-side validation matching backend rules.
  - Saves via POST (create) or PUT (update).
  - Shows inline validation errors.
- Route: `/configuration/agents`.
- Navigation: add a "Configuration" menu in the main component with an entry
  "Agents" (and placeholders for Template Groups, Templates, Effects that are
  implemented in later steps).

### Completion Status

STATUS: DONE

---

## Step 3. Template Group Configuration

### Description

Implement the **Template Group** and **Template Group Item** components under the
CONFIGURATION WORK FLOW.

Purpose:
- Allow users to create, view, edit, and delete template groups.
- A Template Group is a named collection of related editing templates (e.g.
  YouTube Videos, Podcasts, Marketing Videos).
- Group items link templates to a group (many-to-many).

Business rules:
- Group name is required and unique.
- A group can contain zero or more templates.
- A template can belong to zero or more groups.
- The same template cannot be added twice to the same group (409 conflict).
- Items have a `sort_order` for display ordering.
- Adding templates to groups becomes fully operational once Step 4 creates
  templates. Step 3 implements the group and item management API/UI; the
  "add template to group" picker is completed in Step 4.

Dependencies:
- Step 1 (skeleton and navigation).
- Step 2 (configuration area navigation).
- `tblTemplate` is created in Step 4; therefore Step 3 creates
  `tblGroupTemplateItem` with `template_id` but finalizes its foreign key to
  `tblTemplate` in Step 4 via migration.

### Database

Create `tblGroupTemplate` and `tblGroupTemplateItem`.

Requirements:
- `tblGroupTemplate` exactly as defined in section 5.3.
- `tblGroupTemplateItem` exactly as defined in section 5.4. In Step 3, create the
  table with `template_id INTEGER NOT NULL` and the unique constraint, but the
  FK to `tblTemplate` is added in Step 4 (rebuild table: create new table with FK,
  copy data, drop old table, rename).
- Index on `tblGroupTemplate.name` (unique) and on
  `tblGroupTemplateItem.group_template_id`.
- Database operations: group CRUD; item insert, delete, update sort order, list
  items by group (LEFT JOIN `tblTemplate` once it exists for display names).

### Backend

Files and responsibilities:
- `app/models/group.py` — Pydantic schemas:
  - `GroupCreate { name: str, description: str | None = None }`
  - `GroupUpdate`
  - `GroupRead { id, name, description, createdAt, updatedAt }`
  - `GroupItemRead { id, groupTemplateId, templateId, templateName?, sortOrder }`
- `app/dal/group_dal.py` — CRUD for `tblGroupTemplate`.
- `app/dal/group_item_dal.py` — CRUD for `tblGroupTemplateItem`.
- `app/routers/groups.py`:
  - `GET /api/groups` → list groups with item counts
    (`{ id, name, description, templateCount, createdAt, updatedAt }`).
  - `POST /api/groups` → create group; 409 `GROUP_NAME_EXISTS` on duplicate.
  - `GET /api/groups/{groupId}` → group detail with its items (joined template
    names when available).
  - `PUT /api/groups/{groupId}` → update group.
  - `DELETE /api/groups/{groupId}` → delete group and its items (cascade);
    projects referencing it get `group_template_id` NULL via FK `ON DELETE SET NULL`.
  - `GET /api/groups/{groupId}/items` → list items with sort order.
  - `POST /api/groups/{groupId}/items` body `{ templateId, sortOrder = 0 }` →
    add item; 404 `TEMPLATE_NOT_FOUND` if template does not exist; 409
    `GROUP_ITEM_EXISTS` on duplicate.
  - `PUT /api/groups/{groupId}/items/{itemId}` body `{ sortOrder }` → reorder.
  - `DELETE /api/groups/{groupId}/items/{itemId}` → remove item.

Validation rules:
- Group name non-empty, max 100 characters.
- `sortOrder` integer >= 0.
- `templateId` integer > 0.

Error handling:
- Missing group → 404 `GROUP_NOT_FOUND`.
- Missing item → 404 `GROUP_ITEM_NOT_FOUND`.

### Frontend

Files and responsibilities:
- `core/models/group.ts` — `TemplateGroup`, `GroupItem` interfaces.
- `core/services/group.service.ts` — CRUD + item operations.
- `features/configuration/template-group/template-group.component.ts`
  (`template-group-component`):
  - List of groups (name, description, template count).
  - Add/Edit/Delete group (Material dialog with name + description).
  - Clicking a group navigates to its items view.
- `features/configuration/template-group/template-item.component.ts`
  (`template-item-component`):
  - Shows the selected group name.
  - Lists the group's items (template name when available, sort order).
  - Remove item button (with confirmation).
  - Reorder items (up/down buttons that call the update endpoint).
  - "Add Template" button; until Step 4 is complete it is disabled with a tooltip
    "Create templates first". In Step 4 this button opens the template picker.
- Routes:
  - `/configuration/groups`
  - `/configuration/groups/:groupId/items`
- Navigation: add "Template Groups" entry to the Configuration menu.

### Completion Status

STATUS: DONE

---

## Step 4. Template Configuration

### Description

Implement the **Template** and **Template Resource - Configuration** components
under the CONFIGURATION WORK FLOW.

Purpose:
- Allow users to create, view, edit, and delete templates.
- A template defines a specific editing configuration or visual composition used
  by the AI agent during editing.
- Two template types:
  - Type 1 = Pre-Edit Template (remove segments, cut silence, filters,
    brightness/contrast).
  - Type 2 = Edit Template (memes, images, clips, BGM, sound effects, text
    overlays, compositions, transitions, zoom, transparency).
- Templates have configurable resources (IMAGE, VIDEO, AUDIO, PROMPT_VIDEO,
  PROMPT_AUDIO) that describe media elements and their size/position.
- This step also completes the template-group assignment flow from Step 3.

Business rules:
- Template name is required.
- Template type is required: 1 (pre-editing) or 2 (editing).
- `transparency` is an integer 0..100 (default 100).
- `duration` is optional (seconds, positive number). `NULL` = not set.
- `sizeX` / `sizeY` are optional positive integers. `NULL` = not set.
- `keepAudio` is a tri-state flag: `1` = keep audio, `0` = drop audio,
  `NULL` = not set (the agent decides).
- `cutVideo` is a tri-state flag stored as the source of truth: `1` = cut the
  video, `0` = keep the video, `NULL` = not set (the agent decides).
  `keepVideo` is the computed inverse of `cutVideo` (`1 - cutVideo`, or `NULL`);
  the API still accepts `keepVideo` on write for backwards compatibility and
  always exposes both `cutVideo` and `keepVideo`.
- Optional template fields are cleared by explicitly sending `null`; omitting a
  field in `PUT /api/templates/{templateId}` leaves it unchanged.
- A template resource has a type from the allowed list. Every other resource
  field (`prompt`, `filePath`, `sizeX`, `sizeY`, `positionX`, `positionY`,
  `sortOrder`, `timeIni`) is optional and stored as `NULL` when not set.
  - `timeIni` is the timestamp where the resource starts appearing in the video,
    normalized to `MM:SS` (e.g. `"01:35"`; `HH:MM:SS` once the value has hours).
  - `IMAGE`: file/URL is optional; when set, at most one of file or URL.
  - `VIDEO`: file/URL is optional; when set, at most one of file or URL.
  - `AUDIO`: file/URL is optional; when set, at most one of file or URL.
  - `PROMPT_VIDEO`: prompt text is optional; resolved later via SerpAPI.
  - `PROMPT_AUDIO`: prompt text is optional; resolved later via SerpAPI.
  - `sortOrder` is an optional integer >= 0; resources are listed ascending
    with `NULL` sort orders last.
- Template resources are uploaded and stored under
  `data/assets/templates/{templateId}/`.

Dependencies:
- Step 3 (groups exist; group item management UI).
- Step 1 (skeleton/storage).

### Database

Create `tblTemplate` and `tblTemplateResource`.

Requirements:
- `tblTemplate` exactly as defined in section 5.5.
- `tblTemplateResource` exactly as defined in section 5.6.
- Migration: add the foreign key `tblGroupTemplateItem.template_id → tblTemplate(id)
  ON DELETE CASCADE` by rebuilding the table if necessary.
- Indexes: `idx_template_type`, `idx_template_project`,
  `idx_resource_template`.
- Database operations: template CRUD; resource CRUD; delete cascade for
  resources and group items when a template is deleted.

### Backend

Files and responsibilities:
- `app/models/template.py` — Pydantic schemas:
  - `TemplateCreate { name, type, duration?, prompt?, transparency?, sizeX?, sizeY?, keepAudio?, keepVideo?, cutVideo? }` — the optional fields are nullable (`null` = not set)
  - `TemplateUpdate` (all optional, nullable; omitted fields stay unchanged)
  - `TemplateRead` (template + nested `resources` and `effects` arrays; exposes `keepAudio`, `cutVideo` and computed `keepVideo`)
- `app/models/resource.py`:
  - `ResourceCreate { type, prompt?, url?, sizeX?, sizeY?, positionX?, positionY?, sortOrder?, timeIni? }` (all nullable; file uploaded separately as multipart)
  - `ResourceUpdate`
  - `ResourceRead`
- `app/dal/template_dal.py` — template CRUD with nested resource/effect loading.
- `app/dal/resource_dal.py` — resource CRUD.
- `app/services/storage_service.py` — extend with:
  - `save_template_resource_file(template_id, upload_file) -> path` — saves to
    `data/assets/templates/{template_id}/` with a unique name; validates extension.
  - `allowed_extensions(type)` — images: png/jpg/jpeg/webp/gif; videos:
    mp4/mov/avi/mkv/webm; audio: mp3/wav/m4a/flac/ogg.
- `app/routers/templates.py`:
  - `GET /api/templates?type=1|2` → list templates (optionally filtered by type),
    each with resource count and effect count.
  - `POST /api/templates` → create template.
  - `GET /api/templates/{templateId}` → template with `resources` and `effects`.
  - `PUT /api/templates/{templateId}` → update template.
  - `DELETE /api/templates/{templateId}` → delete template, its resources, its
    effects, and its group items (cascade).
  - `GET /api/templates/{templateId}/resources` → list resources.
  - `POST /api/templates/{templateId}/resources` (multipart/form-data) →
    create resource. Fields: `type`, `prompt`, `url`, `sizeX`, `sizeY`,
    `positionX`, `positionY`, `sortOrder`, `timeIni`, optional `file`. Validation
    depends on type (see business rules). Saves uploaded file and stores path in
    `file_path`.
  - `PUT /api/resources/{resourceId}` → update resource (can replace file).
  - `DELETE /api/resources/{resourceId}` → delete resource and its effects.
  - `GET /api/resources/{resourceId}` → resource detail.
  - `GET /api/resources/{resourceId}/properties` → technical properties of the
    stored file (see Step 8); 404 for remote URLs and missing files.

Validation rules:
- Template type must be 1 or 2.
- `transparency` 0..100.
- `duration` > 0 when provided.
- `sizeX`/`sizeY` positive integers when provided.
- Resource type in allowed list.
- Resource type IMAGE/VIDEO/AUDIO may have neither `file` nor `url`; when a
  source is given it must be at most one of `file` or `url` (not both).
- Resource type PROMPT_VIDEO/PROMPT_AUDIO `prompt` is optional and no file is
  required.
- Numeric resource fields (`sizeX`, `sizeY`, `positionX`, `positionY`,
  `sortOrder`) are optional; blank form values are stored as `NULL`;
  `sortOrder` must be >= 0 when provided.
- `timeIni` is optional free text; blank values are stored as `NULL` and
  timestamps are normalized to `MM:SS` (`HH:MM:SS` with hours).
- Uploaded file extension must match the declared type.

Error handling:
- Missing template/resource → 404.
- Invalid file type → 400 `INVALID_FILE_TYPE`.
- File too large → 400 `FILE_TOO_LARGE`.
- Missing required file/prompt → 400 `VALIDATION_ERROR`.

### Frontend

Files and responsibilities:
- `core/models/template.ts`, `core/models/resource.ts`.
- `core/services/template.service.ts`, `core/services/resource.service.ts`.
- `features/configuration/template/template.component.ts` (`template-component`):
  - Tabs or filter for Pre-editing (type 1) and Editing (type 2).
  - List of templates: name, type badge, duration, transparency, prompt, size X,
    size Y, keep audio, cut video, resource count, effect count. Unset optional
    values render as "Not set".
  - Add/Edit/Delete template.
  - "Add to Group" action per template → opens group picker dialog → calls
    `POST /api/groups/{groupId}/items` (completes Step 3 flow).
  - Clicking a template navigates to its resource/effect detail.
- `features/configuration/template/template-form.component.ts`:
  - Fields: Name, Type radio (Pre-editing/Editing), Duration (number, optional),
    Prompt (textarea), Transparency (slider 0-100), Size X, Size Y (optional),
    Keep Audio (tri-state select: Not set / Yes / No), Cut Video (tri-state
    select: Not set / Yes / No — stored as `cutVideo`).
  - Optional fields send `null` when "Not set"/blank so the backend clears them.
  - Client-side validation matching backend rules.
- `features/configuration/template/template-resource.component.ts`
  (`template-resource` component):
  - Lists resources of the selected template with type badge and preview
    (thumbnail for images, Video.js for videos, HTML5 audio for audio).
  - Add/Edit/Remove resource.
  - Resource form:
    - Type select (IMAGE/VIDEO/AUDIO/PROMPT_VIDEO/PROMPT_AUDIO).
    - If IMAGE/VIDEO/AUDIO: file upload input + OR URL text field.
    - If PROMPT_VIDEO/PROMPT_AUDIO: prompt textarea with help text "Resolved via
      SerpAPI search during the editing process".
    - Size X / Size Y / Position X / Position Y / Sort Order numeric inputs
      (all optional; blank = NULL).
    - Time Ini text input (`MM:SS`, optional; blank = NULL).
  - Upload progress indicator for file uploads.
- Routes:
  - `/configuration/templates`
  - `/configuration/templates/:templateId`
- Navigation: add "Templates" entry to the Configuration menu.

### Completion Status

STATUS: DONE

---

## Step 5. Effects Configuration

### Description

Implement the **Effects** management functionality under the CONFIGURATION WORK
FLOW.

Purpose:
- Provide a catalog of available video/audio effects backed by documented MoviePy
  capabilities (see section 6).
- Allow users to browse the catalog and attach configured effects to templates
  (`tblTemplateEffects`) and to template resources (`tblResourceEffects`).
- Effects are stored by uppercase name with up to four text parameters.
- Define the backend effect engine that maps each effect to MoviePy operations.
  This engine is executed later in Steps 8 and 9.

Business rules:
- An effect is identified by its uppercase `effectName` (e.g. `EFFECT_ZOOM`).
- Parameter values are stored as text in `parameter_1` .. `parameter_4`.
- The backend validates that an effect name exists in the catalog.
- Parameter values are validated against the catalog parameter definitions
  (type, min/max, options).
- Removing an effect from a template or resource deletes only that effect row.

Dependencies:
- Step 4 (templates and resources exist).
- MoviePy v2 documented capabilities.

### Database

Create `tblTemplateEffects` and `tblResourceEffects`.

Requirements:
- `tblTemplateEffects` exactly as defined in section 5.7.
- `tblResourceEffects` exactly as defined in section 5.8.
- Indexes: `idx_template_effects_template`,
  `idx_resource_effects_resource`.
- Database operations: insert effect, delete effect, list effects by template,
  list effects by resource.

### Backend

Files and responsibilities:
- `app/effects/list_effects.py` — the effect catalog. Define an `EFFECTS` list
  of dictionaries, one per effect, with:
  - `name` (uppercase)
  - `label`
  - `description`
  - `category` (`visual`, `time`, `audio`, `transition`)
  - `target` (`video`, `audio`, `both`)
  - `parameters`: ordered list of parameter definitions
    `{ key, label, type ('number'|'text'|'select'), default, min?, max?, options? }`.

  The catalog MUST include all 16 core effects defined in section 6.1 with the
  exact names and parameter order. It SHOULD also include the additional effects
  listed in section 6.2.

- `app/effects/moviepy_effects.py` — the effect engine:
  - `apply_effect(clip, effect_name, params: list[str]) -> clip`
  - Maps each catalog effect to its MoviePy v2 implementation (see section 6).
  - Returns a NEW clip (MoviePy `with_*` semantics); never mutates the input.
  - Handles numeric parsing of text parameters with safe defaults.
  - For `EFFECT_ZOOM` and `EFFECT_SCROLL`, implement custom MoviePy `Effect`
    classes or `transform`/`image_transform` functions that animate scale/position
    over time.
  - Audio effects (`EFFECT_VOLUME`, `EFFECT_AUDIO_FADE_IN`, `EFFECT_AUDIO_FADE_OUT`)
    are applied with `afx.*` via `with_effects`.

- `app/models/effect.py` — Pydantic schemas:
  - `EffectDefinition` (catalog item)
  - `EffectCreate { effectName: str, parameter1?: str, parameter2?: str, parameter3?: str, parameter4?: str }`
  - `EffectRead { id, effectName, parameter1..4 }`
- `app/dal/effect_dal.py` — insert/delete/list for both effect tables.
- `app/routers/effects.py`:
  - `GET /api/effects` → full catalog.
  - `GET /api/effects/{effectName}` → one catalog definition or 404.
  - `GET /api/templates/{templateId}/effects` → effects attached to template.
  - `POST /api/templates/{templateId}/effects` → attach effect to template;
    validates effect name and parameters; 400 `UNKNOWN_EFFECT` or
    `INVALID_EFFECT_PARAMETERS`.
  - `DELETE /api/templates/{templateId}/effects/{effectId}` → remove effect.
  - `GET /api/resources/{resourceId}/effects` → effects attached to resource.
  - `POST /api/resources/{resourceId}/effects` → attach effect to resource.
  - `DELETE /api/resources/{resourceId}/effects/{effectId}` → remove effect.

Validation rules:
- `effectName` must exist in the catalog (uppercase match).
- Numeric parameters must parse as numbers and respect min/max.
- Select parameters must be one of the allowed options.
- Text parameters max 500 characters.

### Frontend

Files and responsibilities:
- `core/models/effect.ts` — `EffectDefinition`, `EffectParameter`,
  `AppliedEffect` interfaces.
- `core/services/effects.service.ts` — `getCatalog()`, `getTemplateEffects()`,
  `addTemplateEffect()`, `removeTemplateEffect()`, `getResourceEffects()`,
  `addResourceEffect()`, `removeResourceEffect()`.
- `features/configuration/effects/effects.component.ts`:
  - Browsable catalog grouped by category.
  - Each effect card shows name, description, target badge, and its parameters
    with defaults.
  - Route: `/configuration/effects`.
- `features/configuration/effects/effect-form.component.ts`:
  - Dynamically renders a form field per catalog parameter (number input with
    min/max, text input, select with options).
  - Validates values client-side.
  - Used for both add and edit of an applied effect.
- Integrate effects management into Step 4 components:
  - `TemplateComponent` detail and `TemplateResourceComponent` each get an
    "Effects" section that:
    - Lists applied effects (name + parameter values).
    - Provides "Add Effect" (opens catalog picker → effect form).
    - Provides "Remove" per applied effect.
- Navigation: add "Effects" entry to the Configuration menu.

### Completion Status

STATUS: DONE

---

# 3. CREATING WORK FLOW

---

## Step 6. Upload File

### Description

Implement the **1. Upload File** component of the CREATING WORK FLOW.

Purpose:
- The user uploads the original raw video footage.
- The backend saves the file into the project source folder, extracts video
  metadata using MoviePy, generates a poster/thumbnail, and updates the project.

Business rules:
- Allowed video extensions: `mp4`, `mov`, `avi`, `mkv`, `webm`, `mpeg`, `mpg`.
- Maximum file size: configurable via env `MAX_UPLOAD_SIZE_MB` (default 2048 MB).
- The uploaded file must be readable by MoviePy; if not, the upload is rejected
  and the stored file is deleted.
- Uploading a new file replaces the previous source file.
- After a successful upload, project status becomes `UPLOADED`; `step` remains 0.
- Metadata extracted: duration (seconds), width, height, fps, file
  size, original file name, poster path.

Dependencies:
- Step 1 (project exists with folders).
- MoviePy available on the backend.

### Database

No new tables. Populate existing `tblProject` columns:

- `source_file` → path to the saved source video.
- `original_file_name` → original uploaded file name.
- `file_size` → bytes.
- `poster_path` → path to generated poster image.
- `duration`, `width`, `height`, `fps` → extracted metadata.
- `status` → `UPLOADED`.
- `updated_at` → current timestamp.

Required database operations:
- Update project by id with the fields above.
- (Read project by id to verify it exists before upload.)

### Backend

Files and responsibilities:
- `app/routers/upload.py`:
  - `POST /api/projects/{projectId}/upload` (multipart/form-data, field `file`):
    1. Validate project exists (404 `PROJECT_NOT_FOUND`).
    2. Validate file extension (400 `INVALID_FILE_TYPE`).
    3. Validate file size (400 `FILE_TOO_LARGE`).
    4. Stream/save the file to
       `data/projects/{projectId}/source/original_{ext}` using the storage
       service.
    5. Extract metadata with `media_service.extract_metadata(path)`.
    6. Generate poster with `media_service.generate_poster(path, projectId)`
       (use `clip.save_frame(poster_path, t=0)` or `t=1`; fall back to `t=0`).
    7. If MoviePy cannot read the file, delete it and return 422
       `UNREADABLE_VIDEO`.
    8. Update `tblProject` fields; set `status = 'UPLOADED'`.
    9. Return the updated project with metadata.
  - `GET /api/projects/{projectId}/poster` → serve the poster image (for later
    preview use).
- `app/services/media_service.py`:
  - `extract_metadata(path) -> dict` — opens `VideoFileClip` inside a `with`
    block; returns `{ duration, width, height, fps }`.
  - `generate_poster(path, project_id) -> str` — saves a frame and returns the
    poster path.
  - Always close clips in a `finally` block.
- `app/services/storage_service.py`:
  - `save_upload(upload_file, destination) -> int` — chunked copy; returns bytes
    written.
  - `allowed_video_extension(filename) -> bool`.

Error handling:
- `PROJECT_NOT_FOUND`, `INVALID_FILE_TYPE`, `FILE_TOO_LARGE`,
  `UNREADABLE_VIDEO`, `STORAGE_ERROR`.

### Frontend

Files and responsibilities:
- `core/services/upload.service.ts`:
  - `upload(projectId, file, onProgress)` using `XMLHttpRequest` to report
    upload progress (Angular `HttpClient` can also report progress via events).
- `features/creating/upload/upload.component.ts` (`upload-component`):
  - Drop zone ("Drop your file here") using Angular Material + drag/drop events.
  - "Browse" button opens a native file picker with accepted video extensions.
  - Shows selected file name and size.
  - Validates extension and size client-side before upload.
  - Progress bar during upload.
  - On success: shows extracted metadata (duration, resolution, fps, audio
    present) and a success snackbar.
  - On error: shows inline error message and allows retry.
  - "Next" button navigates to the Select Template Group step (enabled only
    after successful upload).
  - "Replace file" allows uploading again.
- Update `ViewWorkComponent`:
  - Render `UploadComponent` when the project step/status indicates the upload
    stage (step 0, status CREATED/UPLOADED).
  - Highlight the "Upload File" stepper step.

### Completion Status

STATUS: DONE

---

## Step 7. Select a Template Group

### Description

Implement the **2. Select a Template Group** component of the CREATING WORK
FLOW, including the **Process Settings** screen.

Purpose:
- The user selects a template group for the uploaded video.
- The user reviews the templates contained in the group and chooses which ones
  to include.
- The user configures process settings: export options and output size.
- Saving the configuration assigns the group and selected templates to the
  project, and prepares the project for the Pre-Editing Process.

Business rules:
- The project must have an uploaded source file (status `UPLOADED` or later)
  before selecting a group.
- A group must be selected (non-null).
- At least one template must be selected from the group (default: all templates
  in the group are pre-selected).
- Selected templates are stored in `tblProjectTemplate` with `phase` copied from
  the template type (1 or 2) and `approved = 0`, `removed = 0`.
- Process settings:
  - `outputWidth` / `outputHeight` positive integers (optional).
  - `keepAudio` boolean, default true.
  - `exportFps` (1..60, default 24), `exportCodec` (default `libx264`),
    `exportAudioCodec` (default `aac`), `exportBitrate` optional.
- After saving, project status becomes `SETTINGS_SAVED`.

Dependencies:
- Steps 3, 4, 5 (groups/templates/resources/effects configuration).
- Step 6 (uploaded video).

### Database

Populate/update `tblProject` columns:
- `group_template_id`, `output_width`, `output_height`, `keep_audio`,
  `export_fps`, `export_codec`, `export_audio_codec`, `export_bitrate`, `status`,
  `updated_at`.

Create `tblProjectTemplate` exactly as defined in section 5.9.

Required database operations:
- Update project settings.
- Delete existing `tblProjectTemplate` rows for the project, then insert the new
  selection (replace semantics).
- Select groups with template counts; select group detail with templates and
  nested resources/effects.

### Backend

Files and responsibilities:
- `app/models/project_template.py` — Pydantic schemas:
  - `ProjectSettingsUpdate { outputWidth?, outputHeight?, keepAudio?, exportFps?, exportCodec?, exportAudioCodec?, exportBitrate? }`
  - `GroupSelectionCreate { groupId: int, templateIds: list[int] }`
  - `ProjectTemplateRead { id, projectId, templateId, phase, approved, removed, sortOrder }`
- `app/dal/project_template_dal.py` — replace selection, list by project, update
  approval state.
- `app/routers/groups.py` — already provides `GET /api/groups` and
  `GET /api/groups/{groupId}` (with templates/resources/effects).
- `app/routers/projects.py` — add:
  - `PUT /api/projects/{projectId}/settings` → save process settings; validate
    fields; set status `SETTINGS_SAVED`.
  - `POST /api/projects/{projectId}/group` body `GroupSelectionCreate` →
    validate group exists; validate every `templateId` belongs to the group
    (`tblGroupTemplateItem`); replace project template selection; set
    `group_template_id`; set status `SETTINGS_SAVED`.
  - `GET /api/projects/{projectId}/selection` → selected templates with nested
    resources/effects for review.

Validation rules:
- `exportFps` 1..60.
- `outputWidth`/`outputHeight` positive integers when provided.
- `keepAudio` boolean.
- `templateIds` non-empty; every id must belong to the selected group.

Error handling:
- Project not found → 404.
- Group not found → 404 `GROUP_NOT_FOUND`.
- Template not in group → 400 `TEMPLATE_NOT_IN_GROUP`.
- No source file uploaded → 400 `SOURCE_FILE_REQUIRED`.

### Frontend

Files and responsibilities:
- `core/models/project.ts` — extend with settings fields and `ProjectTemplate`.
- `core/services/project.service.ts` — add `saveSettings()`, `assignGroup()`,
  `getSelection()`.
- `features/creating/select-template-group/select-template-group.component.ts`:
  - Lists template groups (name, description, template count) from
    `GET /api/groups`.
  - User selects a group; the component then loads
    `GET /api/groups/{groupId}` and displays its templates.
  - Each template row shows: name, type badge (Pre-editing/Editing), duration,
    resource count, effect count, and a checkbox to include/exclude it.
  - Default: all templates checked.
  - Validation: at least one template selected.
- `features/creating/select-template-group/settings.component.ts`
  (`settings-component`, "3. Process Settings"):
  - Export options section: FPS, codec, audio codec, bitrate.
  - Output size: width, height.
  - Save & Continue button → saves settings then assigns group+selection
    (`PUT /api/projects/{id}/settings` then `POST /api/projects/{id}/group`),
    then navigates to the Pre-Editing Process step.
  - Back button returns to Upload File.
- Update `ViewWorkComponent`:
  - Render `SelectTemplateGroupComponent` / `SettingsComponent` for the
    appropriate workflow stage.
  - Highlight "Select Template Group" and "Process Settings" stepper steps.

### Completion Status

STATUS: DONE

---

```markdown
## Step 8. Pre-Editing Process

### Description

Implement the **3.1 Pre-Editing Process** component of the CREATING WORK FLOW.

Purpose:
- Analyze the uploaded video and prepare pre-editing instructions.
- Run Whisper transcription with word timestamps and group words into
  sentence-level segments.
- Extract video and audio metadata.
- Perform AI-assisted content analysis using the configured agent and the
  selected **pre-editing templates (type 1)**.
- The AI agent MUST suggest "tips" **based only on the existing pre-editing
  templates** selected for the project. It must not invent new editing rules.
- Every LangChain invocation MUST return a **structured JSON plan** containing
  all the templates the agent selected and the exact timestamps where each
  template must be applied.
- The JSON plan is saved to the project folder, persisted to the database, and
  presented to the user for review (approve/remove).
- After approval, the backend applies the approved tips with MoviePy and
  generates an intermediate pre-edited video.

Workflow (backend):

1. Load the project and its source video.
2. Transcribe the audio with Whisper (word timestamps). Save
   `transcript.json` and `transcript.txt` to
   `data/projects/{projectId}/transcripts/`.
3. Detect silent/quiet intervals by analyzing audio energy.
4. Build sentence-level segments with `start`, `end`, and transcription text.
5. Load the project's **pre-editing templates (type 1)** from
   `tblProjectTemplate` / `tblTemplate`, including each template's:
   - `id`, `name`, `prompt`, `duration`, `transparency`, `size_x`, `size_y`
   - nested `resources` and `effects`
6. Build the LangChain prompt:
   - system prompt = `tblAgent.prompt` + global instructions (see
     "AI Suggestion Contract" below)
   - user payload = video metadata, sentence segments with timestamps,
     silence intervals, project settings (`keep_audio`), and
     the **complete template catalog for this phase**
7. Invoke the agent and parse the response as the structured
   **Pre-Edit Plan JSON** (schema below).
8. Validate the plan:
   - every `templateId` must exist and be a type-1 template assigned to the
     project
   - all timestamps must be within the source duration
   - invalid tips are dropped and reported in the job message
9. Save the plan file to
   `data/projects/{projectId}/pre_edit_plan.json`.
10. Persist the plan:
    - `tblProjectSegment` — one row per tip/segment with `start`, `end`,
      `transcription`, `suggestion`, `action_type`, `template_id`,
      `approved = 0`, `removed = 0`
    - `tblProjectTemplate` — mark all type-1 templates used by the plan
      (`phase = 1`, `approved = 0`, `removed = 0`)
11. Show the review screen to the user.
12. After user approval, render the pre-edited video:
    - Apply approved CUT tips by removing those time ranges.
    - Apply approved FILTER/TRANSITION/EFFECT tips to their subclips using
      the effects engine from Step 5.
    - Concatenate kept clips in chronological order.
    - Write `data/projects/{projectId}/processed/pre_edit_output.mp4` using
      the project export settings.
    - Close all MoviePy clips.
13. Update `tblProject.source_file` to the new file, set `step = 1`,
    `status = 'PRE_EDIT_DONE'`.

Business rules:
- Only templates of type 1 (pre-editing) are passed to the agent in this step.
- The agent MUST select templates only from the provided catalog.
- Every generated tip MUST include a template reference and a timestamp range.
- The user must approve or remove each tip before rendering.
- Tips marked `removed` (or `CUT`) are excluded from the rendered video.
- If the video has no audio, skip Whisper and use metadata-only analysis.
- The pre-edited output becomes the new source file for the Editing Process.

Dependencies:
- Steps 2 (agents), 4/5 (templates/resources/effects), 6 (upload),
  7 (group + settings).
- Whisper, LangChain, and MoviePy available.

---

### AI Suggestion Contract — Pre-Edit Plan JSON (Step 8)

Every LangChain invocation in this step MUST return a single JSON object that
conforms to the following schema. The backend saves the exact JSON to
`data/projects/{projectId}/pre_edit_plan.json` and also persists it relationally.

```json
{
  "phase": "PRE_EDIT",
  "projectId": 12,
  "generatedAt": "2025-01-01T10:00:00Z",
  "tips": [
    {
      "order": 0,
      "templateId": 8,
      "templateName": "Cut Silent Sections",
      "actionType": "CUT",
      "start": 10.5,
      "end": 14.2,
      "reason": "Silent section with no speech detected.",
      "effects": []
    },
    {
      "order": 1,
      "templateId": 9,
      "templateName": "Brightness Boost",
      "actionType": "FILTER",
      "start": 6.0,
      "end": 10.5,
      "reason": "Segment is darker than the rest of the video.",
      "effects": [
        { "effectName": "EFFECT_LUMINOSITY_CONTRAST", "parameters": ["0", "20"] }
      ]
    }
  ]
}
```

Field rules:

- `phase` — always `"PRE_EDIT"`.
- `projectId` — the current project id.
- `generatedAt` — ISO-8601 timestamp of generation.
- `tips` — ordered array of suggestions. Each tip:
  - `order` — integer, chronological order starting at 0.
  - `templateId` — MUST be the id of an existing type-1 template from the
    catalog provided to the agent.
  - `templateName` — the catalog name of that template (for human review).
  - `actionType` — one of `KEEP`, `CUT`, `FILTER`, `TRANSITION`, `EFFECT`.
    - `CUT` removes the time range.
    - `FILTER` / `TRANSITION` / `EFFECT` apply the tip's effects to the range.
    - `KEEP` keeps the range unchanged (used for explicit approval).
  - `start`, `end` — floats in seconds; `0 <= start < end <= videoDuration`.
    If a template has `duration` set, `end` may be omitted and defaults to
    `start + template.duration`; otherwise `end` is required.
  - `reason` — short human-readable justification.
  - `effects` — array of effects to apply to that range. Each effect:
    - `effectName` — an existing effect from the Step 5 catalog (uppercase).
    - `parameters` — array of 0-4 string values matching that effect's
      parameter definition. Defaults are used when omitted.

Prompt construction rules (backend):
- The system prompt is `tblAgent.prompt`.
- The user message includes the section "TEMPLATE CATALOG" listing every
  selected type-1 template with `id`, `name`, `prompt`, `duration`,
  `transparency`, `sizeX`, `sizeY`, and nested `resources` / `effects`.
- The instruction text MUST state:
  - "Suggest tips ONLY using templates from the provided catalog."
  - "For every selected template, return the exact timestamps where it applies."
  - "Never invent template ids, effect names, or resource ids."
  - "Return only the JSON object defined by the schema."

Validation rules (backend, after parsing):
- Unknown `templateId` → tip rejected with a warning in the job message.
- `actionType` not in the allowed set → normalized to `KEEP`.
- `start`/`end` outside the source duration → clamped to valid bounds.
- `start >= end` → tip rejected.
- Unknown `effectName` or invalid `parameters` → effect ignored for that tip.

### Database

Create `tblProjectSegment` (section 5.10) and `tblJob` (section 5.11).

Populate/update:
- `tblProjectSegment` — one row per tip with `start_time`, `end_time`,
  `suggestion` (the tip `reason`), `action_type`, `template_id`,
  `transcription` (the matching sentence text, if any), `approved = 0`,
  `removed = 0`.
- `tblProjectTemplate` — rows for the type-1 templates used by the plan
  (`phase = 1`, `approved = 0`, `removed = 0`), updated by the review.
- `tblJob` — jobs `PRE_EDIT_ANALYSIS` and `PRE_EDIT_RENDER`.
- `tblProject` — `source_file`, `step = 1`, `status`, `updated_at`.

Required database operations:
- Insert/list/update segments.
- Update project template approval state.
- Insert/update job rows.
- Update project.

### Backend

Files and responsibilities:
- `app/models/plan.py` — Pydantic schemas:
  - `PlanEffect { effectName: str, parameters: list[str] = [] }`
  - `PreEditTip { order: int, templateId: int, templateName: str,
    actionType: Literal['KEEP','CUT','FILTER','TRANSITION','EFFECT'],
    start: float, end: float | None = None, reason: str,
    effects: list[PlanEffect] = [] }`
  - `PreEditPlan { phase: Literal['PRE_EDIT'], projectId: int,
    generatedAt: str, tips: list[PreEditTip] }`
- `app/services/transcription_service.py`:
  - `transcribe(path, project_id) -> list[Segment]` using Whisper with
    `word_timestamps=True`.
  - Group words into sentence-level segments.
  - Save `transcript.json` and `transcript.txt` to the transcripts folder.
- `app/services/plan_service.py`:
  - `build_template_catalog(project_id, phase) -> list[dict]` — loads
    templates with nested resources/effects.
  - `render_pre_edit_prompt(agent_prompt, project, segments, silence,
    catalog) -> str` — builds the LangChain prompt.
  - `invoke_pre_edit_plan(...) -> PreEditPlan` — invokes LangChain with
    structured output:
    - Use `model.with_structured_output(PreEditPlan)` when supported;
      otherwise use `PydanticOutputParser` / `JsonOutputParser`.
    - On parse failure, retry up to 2 times, appending the parse error to the
      prompt.
    - Raise `PLAN_GENERATION_FAILED` if all retries fail.
  - `validate_pre_edit_plan(plan, project, catalog) -> PreEditPlan` — applies
    the validation rules above.
  - `save_plan_file(project_id, "pre_edit_plan.json", plan_dict)` — writes the
    raw JSON to `data/projects/{projectId}/pre_edit_plan.json`.
- `app/services/job_service.py`:
  - `create_job`, `update_job`, `run_background` (reused from the common
    background-job service).
- `app/services/editing_service.py`:
  - `render_pre_edit(project_id, approved_tip_ids)`:
    - Load the approved tips sorted by `start`.
    - Build the kept timeline by removing CUT ranges (use
      `with_section_cut_out` sequentially or build subclips and concatenate).
    - For FILTER/TRANSITION/EFFECT tips, apply `effects` to the matching
      subclip via `apply_effect` from Step 5.
    - Concatenate and write
      `data/projects/{projectId}/processed/pre_edit_output.mp4`.
    - Update job progress; close all clips in `finally`.
    - On success update `tblProject.source_file`, `step = 1`,
      `status = 'PRE_EDIT_DONE'`.
    - On failure set job `ERROR` and leave the original source untouched.
- `app/routers/templates.py`:
  - `GET /api/resources/{resourceId}/properties` → technical properties of a
    locally-stored resource file, probed on demand by
    `app/services/media_service.py::probe_media` (Pillow for images, the ffmpeg
    banner for video/audio) and returned as `{ data: {...} }`; 404
    `RESOURCE_FILE_NOT_FOUND` for remote URLs and missing files. Nothing is
    stored: the UI asks for it only when a resource card is inspected.
- `app/routers/process.py`:
  - `POST /api/projects/{projectId}/pre-edit/start` → validates project state;
    creates `PRE_EDIT_ANALYSIS` job; runs transcription + plan generation in
    background; returns `{ jobId }`.
  - `GET /api/projects/{projectId}/pre-edit/status` → latest job
    `{ status, progress, message, error }`.
  - `GET /api/projects/{projectId}/pre-edit/result` → the persisted tips from
    `tblProjectSegment` joined with template/effect details.
  - `GET /api/projects/{projectId}/pre-edit/plan` → the saved
    `pre_edit_plan.json` (raw JSON).
  - `POST /api/projects/{projectId}/pre-edit/review` body
    `{ items: [{ segmentId, approved, removed }] }` → save review state.
  - `POST /api/projects/{projectId}/pre-edit/apply` → creates
    `PRE_EDIT_RENDER` job; runs `render_pre_edit` in background; returns
    `{ jobId }`.

Reuse:
- `app/effects/moviepy_effects.py` (Step 5) for effect application.
- `app/services/llm_service.py` (Step 2) for the LangChain model factory.

Error handling:
- Missing project/source → 404/400.
- Transcription failure → job `ERROR` with clear message; analysis may
  continue metadata-only.
- LLM or JSON parse failure → retry twice; then job `ERROR`.
- MoviePy render failure → job `ERROR`; keep original source intact.

### Frontend

Files and responsibilities:
- `core/models/segment.ts`, `core/models/job.ts`, `core/models/pre-edit-plan.ts`.
- `core/models/media.ts` — technical properties of a media file
  (`ResourceProperties`, `propertyRows()`) and the formatters the Properties
  panel and the image lightbox use.
- `core/components/image-viewer/image-viewer.component.ts` — zoomable image
  lightbox dialog.
- `core/components/resource-properties/resource-properties.component.ts` —
  panel with the property rows of a resource.
- `core/services/process.service.ts`:
  - `startPreEdit(projectId)`
  - `getPreEditStatus(projectId)` (poll every 2s)
  - `getPreEditResult(projectId)`
  - `getPreEditPlan(projectId)` (raw JSON viewer, optional)
  - `reviewPreEdit(projectId, items)`
  - `applyPreEdit(projectId)`
- `features/creating/pre-edit/pre-edit-process.component.ts`:
  - Opening the step only restores the state of the last run; the pre-editing
    process is started explicitly with the "Start pre-editing" button (no
    auto-start). A finished run always shows its saved transcript and AI
    suggestions again, whatever the project status is, and a project without
    saved process settings shows a hint instead of an error.
  - "Start Pre-Editing" button.
  - Progress phases: "Transcribing audio", "Generating suggestions",
    "Validating plan".
  - Review screen:
    - List of tips as cards, each showing:
      - template name and type badge
      - timecode range (e.g. `00:10 - 00:14`)
      - the tip `reason`
      - chips for each effect
    - Approve / Remove toggle per tip.
    - Select all / clear all controls.
    - Summary: total tips, number of cuts, estimated output duration.
  - "Apply Approved Edits" button → render progress percentage.
  - On success: snackbar and "Next" → Editing Process.
  - Error handling with retry.
- Update `ViewWorkComponent`:
  - Render `PreEditProcessComponent` for the pre-editing stage.
  - Highlight the "Pre-Editing Process" stepper step.

### Implementation note — Generated template cards (as implemented)

The suggestion is reviewed as a list of generated templates; every resource of
a template is one card (`generated-resource`) with its preview and its review
actions.

- Previews: images, videos and audio files are served by
  `GET /api/resources/{resourceId}/file`; remote (unfetched) URLs are used
  directly. A preview that fails to load falls back to the type icon.
- Image lightbox: an image preview is a button (`resource-preview-zoom`) that
  opens `core/components/image-viewer`, a Material dialog with the same
  source, a toolbar (zoom out / zoom level / zoom in / fit / close), zoom
  steps of `1x, 1.5x, 2x, 3x, 4x` where `1x` fits the image into the stage and
  the property rows of the image underneath when they are already loaded.
- Properties panel: the `Properties` button of a card expands
  `core/components/resource-properties` below it (loading spinner, error
  message and one label/value cell per property in a `minmax(190px, 1fr)`
  grid). The file is probed on the first expand through
  `GET /api/resources/{resourceId}/properties` and the answer is cached per
  resource until its media changes: a prompt edit or a refresh drops it and
  re-reads it while the panel stays open. Only local files can be probed, so
  the button is hidden for remote URLs, and the cached properties are cleared
  when a new suggestion replaces the shown one.
- Rows come from `propertyRows()` in `core/models/media.ts`, which only returns
  the values that apply to the media kind: dimensions and aspect ratio
  (images/videos), duration, frame rate, video codec with its profile and both
  bitrates (videos), audio codec / sample rate / channels / bitrate (videos
  with an audio track and audio files, "No audio track" otherwise), format,
  file size and file name. A file ffmpeg cannot read shows the `warning` of the
  payload instead of values.
- The formatting helpers of that module (`formatDuration`, `formatSize`,
  `formatResolution`, `formatFps`, `formatBitrate`, ...) are shared with the
  Job Done step.

### Completion Status

STATUS: NOT DONE

---

## Step 9. Editing Process

### Description

Implement the **3.2 Editing Process** component of the CREATING WORK FLOW.

Purpose:
- Execute the automated video editing workflow after pre-editing.
- Run AI enhancement analysis using the configured agent and the selected
  **edit templates (type 2)**.
- The AI agent MUST suggest "tips" **based only on the existing edit
  templates** selected for the project.
- Every LangChain invocation MUST return a **structured JSON plan** containing
  all the templates the agent selected, the timestamps where each template
  must be applied, and the resource assignments for each application.
- The JSON plan is saved to the project folder.
- Resources of type `PROMPT_VIDEO` / `PROMPT_AUDIO` are resolved via SerpAPI
  (first best result is downloaded to the project assets folder).
- The user reviews, approves, or removes each proposed template application.
- The backend executes the approved plan with MoviePy and exports the final
  video.

Workflow (backend):

1. Load the current source video (the pre-edited output) and the transcript.
2. Load the project's **editing templates (type 2)** from `tblProjectTemplate`
   / `tblTemplate`, including each template's:
   - `id`, `name`, `prompt`, `duration`, `transparency`, `size_x`, `size_y`,
     `keep_audio`, `cut_video`
   - nested `resources` (type, prompt, file path, size, position, sort order)
   - nested `effects`
   - Optional template/resource fields may be `NULL`; the catalog entry omits or
     nulls them and the agent decides the value in the plan (e.g. `duration`,
     `size_x`, `size_y`, `keep_audio`, `cut_video`).
3. Build the LangChain prompt:
   - system prompt = `tblAgent.prompt` + global instructions
   - user payload = video metadata, sentence segments with timestamps,
     transcript, project settings, and the **complete edit template catalog**
4. Invoke the agent and parse the response as the structured
   **Edit Plan JSON** (schema below).
5. Validate the plan:
   - every `templateId` must exist and be a type-2 template assigned to the
     project
   - all timestamps must be within the source duration
   - resource assignments must reference existing resource ids or valid
     PROMPT_* resources
6. Save the plan file to `data/projects/{projectId}/edit_plan.json`.
7. Persist the plan:
   - `tblProjectTemplate` — mark all type-2 templates used by the plan
     (`phase = 2`, `approved = 0`, `removed = 0`)
   - Create project-scoped generated templates in `tblTemplate`
     (`project_id` set) if the agent needs a composition that is not already
     a configured template (only allowed when the catalog does not contain a
     suitable template; still persisted as a template record).
8. Resolve resources:
   - For `PROMPT_VIDEO` / `PROMPT_AUDIO` assignments, call SerpAPI with the
     resource prompt; pick the first best result; download it to
     `data/projects/{projectId}/assets/`; update `tblTemplateResource.file_path`.
   - For URL-based resources, download them into the project assets folder.
   - For uploaded file resources, use the existing path.
9. Show the editing review screen.
10. After approval, render the final video:
    - Build the composition from the base source video.
    - For each approved edit item, apply its template at the specified
      timestamps:
      - background image covering the full video
      - foreground images/videos positioned and sized per the assignment
      - text overlays (`TextClip`)
      - transitions (`CrossFadeIn/Out`, `SlideIn/Out`)
      - zoom and transparency/scroll effects
    - Compose audio with `CompositeAudioClip`: original audio when
      `keep_audio` is true, background music looped/volume/faded, sound
      effects at their timestamps.
    - Write the final video to
      `data/projects/{projectId}/exports/final_{timestamp}.mp4` using export
      settings.
    - Close all clips.
11. Update `tblProject.source_file` to the final video, `step = 2`,
    `status = 'EDIT_DONE'`.
12. Clean temporary render files (keep source, processed, assets, exports,
    transcripts).

Business rules:
- Only templates of type 2 (editing) are passed to the agent in this step.
- The agent MUST select templates only from the provided catalog.
- Every edit item MUST include a template reference, a timestamp range, and
  its resource assignments.
- SerpAPI is only called for `PROMPT_VIDEO`, `PROMPT_AUDIO`, or image
  resources with a prompt and no file. Always pick the first best result.
- Downloaded assets are saved to disk (project `assets` folder) and the
  database (`file_path`).
- The user must approve or remove each item before rendering.
- If `keep_audio` is false, the final video uses `without_audio()` for the
  original track, but added music/sound effects are still allowed.

Dependencies:
- Steps 2 (agents), 4/5 (templates/resources/effects), 8 (pre-edited source).
- LangChain, SerpAPI, MoviePy available.

---

### AI Suggestion Contract — Edit Plan JSON (Step 9)

Every LangChain invocation in this step MUST return a single JSON object that
conforms to the following schema. The backend saves the exact JSON to
`data/projects/{projectId}/edit_plan.json` and also persists it relationally.

```json
{
  "phase": "EDIT",
  "projectId": 12,
  "generatedAt": "2025-01-01T10:05:00Z",
  "items": [
    {
      "order": 0,
      "templateId": 21,
      "templateName": "Meme Overlay",
      "start": 6.0,
      "end": 9.0,
      "reason": "Funny moment; add a meme to increase engagement.",
      "resourceAssignments": [
        {
          "resourceId": 41,
          "type": "IMAGE",
          "prompt": "happy cat meme",
          "start": 6.0,
          "end": 8.0,
          "positionX": "center",
          "positionY": "center",
          "sizeX": 320,
          "sizeY": 240
        }
      ],
      "effects": [
        { "effectName": "EFFECT_ZOOM", "parameters": ["1.0", "1.2", "3"] }
      ]
    },
    {
      "order": 1,
      "templateId": 22,
      "templateName": "Background Music",
      "start": 0.0,
      "end": 120.0,
      "reason": "Add background music for the whole video.",
      "resourceAssignments": [
        {
          "resourceId": 52,
          "type": "AUDIO",
          "prompt": "upbeat background music",
          "start": 0.0,
          "end": 120.0
        }
      ],
      "effects": [
        { "effectName": "EFFECT_VOLUME", "parameters": ["40"] },
        { "effectName": "EFFECT_AUDIO_FADE_IN", "parameters": ["1"] },
        { "effectName": "EFFECT_AUDIO_FADE_OUT", "parameters": ["3"] }
      ]
    }
  ]
}
```

Field rules:

- `phase` — always `"EDIT"`.
- `projectId` — the current project id.
- `generatedAt` — ISO-8601 timestamp of generation.
- `items` — ordered array of template applications. Each item:
  - `order` — integer, chronological order starting at 0.
  - `templateId` — MUST be the id of an existing type-2 template from the
    catalog provided to the agent.
  - `templateName` — the catalog name of that template.
  - `start`, `end` — floats in seconds; `0 <= start < end <= videoDuration`.
    If a template has `duration` set, `end` may be omitted and defaults to
    `start + template.duration`; otherwise `end` is required.
  - `reason` — short human-readable justification.
  - `resourceAssignments` — resources this template application uses:
    - `resourceId` — existing resource id from the catalog, when the template
      already has that resource. Required for `IMAGE` / `VIDEO` / `AUDIO`
      resources that already have a file.
    - `type` — one of `IMAGE`, `VIDEO`, `AUDIO`, `PROMPT_VIDEO`,
      `PROMPT_AUDIO`.
    - `prompt` — required for `PROMPT_VIDEO` / `PROMPT_AUDIO`; the exact
      search prompt to send to SerpAPI. May also be used to describe text
      overlays or generated assets.
    - `start`, `end` — when this resource is visible/audible inside the item
      window.
    - `positionX`, `positionY` — MoviePy-compatible position: pixel number,
      `"center"`, `"left"`, `"right"`, `"top"`, `"bottom"`, or a
      `(x, y)`-style value string.
    - `sizeX`, `sizeY` — display size in pixels.
  - `effects` — effects to apply to this template application:
    - `effectName` — an existing effect from the Step 5 catalog (uppercase).
    - `parameters` — array of 0-4 string values matching that effect's
      parameter definition.

Prompt construction rules (backend):
- The system prompt is `tblAgent.prompt`.
- The user message includes the section "TEMPLATE CATALOG" listing every
  selected type-2 template with `id`, `name`, `prompt`, `duration`,
  `transparency`, `sizeX`, `sizeY`, and nested `resources` / `effects`.
- The instruction text MUST state:
  - "Suggest template applications ONLY using templates from the provided
    catalog."
  - "For every selected template, return the exact timestamps where it
    applies and its resource assignments."
  - "Never invent template ids, resource ids, or effect names."
  - "Return only the JSON object defined by the schema."

Validation rules (backend, after parsing):
- Unknown `templateId` → item rejected with a warning.
- Unknown `resourceId` (for non-PROMPT types) → assignment rejected.
- `PROMPT_VIDEO` / `PROMPT_AUDIO` without `prompt` → assignment rejected.
- `start`/`end` outside the source duration → clamped.
- `start >= end` → item rejected.
- Unknown `effectName` or invalid `parameters` → effect ignored for that item.

### Implementation note — Agent template selection (as implemented)

The editing agent (`app/services/pre_edit_service.py`) answers with a JSON array
of the selected templates, built from the saved `tblAgent.prompt` and the
`{output_format}` prompt variable:

```json
[
  {
    "templateId": 1,
    "resources": [
      {
        "type": "PROMPT_IMAGE",
        "action": "text to search/generate (null for IMAGE/VIDEO/AUDIO)",
        "timeIni": "01:35"
      }
    ],
    "effects": [
      { "effectName": "EFFECT_CUT_VIDEO", "parameters": ["0", "5"] }
    ]
  }
]
```

- Every resource object MUST include `timeIni`: the timestamp (`MM:SS`, e.g.
  `"01:35"`) where the resource starts appearing in the video, taken from the
  transcription timestamps.
- The backend normalizes `timeIni` to `MM:SS` (`HH:MM:SS` with hours), stores it
  on `tblTemplateResource.time_ini` and returns it as `timeIni` in the saved
  suggestion record and in the resource API.
- The Generated Templates list in the pre-editing screen shows each resource's
  `timeIni` next to its type.

### Database

Populate/update:
- `tblProjectTemplate` — edit templates used (phase 2) with `approved` /
  `removed`.
- `tblTemplateResource` — update `file_path` for downloaded SerpAPI assets.
- `tblTemplate` — may create project-scoped generated templates
  (`project_id` set) when required by the plan.
- `tblJob` — jobs `EDIT_ANALYSIS` and `EDIT_RENDER`.
- `tblProject` — `source_file`, `step = 2`, `status`, `updated_at`.

Required database operations:
- Replace/update project template rows for phase 2.
- Update resource file paths.
- Insert/update job rows.
- Update project.

### Backend

Files and responsibilities:
- `app/models/plan.py` — Pydantic schemas:
  - `ResourceAssignment { resourceId: int | None, type:
    Literal['IMAGE','VIDEO','AUDIO','PROMPT_VIDEO','PROMPT_AUDIO'],
    prompt: str | None, start: float, end: float | None,
    positionX: str | float | None, positionY: str | float | None,
    sizeX: int | None, sizeY: int | None }`
  - `EditItem { order: int, templateId: int, templateName: str,
    start: float, end: float | None, reason: str,
    resourceAssignments: list[ResourceAssignment],
    effects: list[PlanEffect] }`
  - `EditPlan { phase: Literal['EDIT'], projectId: int, generatedAt: str,
    items: list[EditItem] }`
- `app/services/serpapi_service.py`:
  - `search_images(query) -> list[str]` — SerpAPI `google_images` engine.
  - `search_videos(query) -> list[str]` — SerpAPI `google_videos` engine.
  - `search_audio(query) -> list[str]` — SerpAPI search for audio files.
  - `download(url, destination) -> path` — download with content-type/size
    checks into `data/projects/{projectId}/assets/`.
  - Uses `SERPAPI_API_KEY`; raises `SERPAPI_ERROR` on failure.
- `app/services/plan_service.py` (shared with Step 8):
  - `build_template_catalog(project_id, phase=2)`.
  - `render_edit_prompt(agent_prompt, project, segments, catalog)`.
  - `invoke_edit_plan(...) -> EditPlan` — LangChain structured output:
    - `model.with_structured_output(EditPlan)` or `JsonOutputParser`.
    - Retry up to 2 times on parse failure.
  - `validate_edit_plan(plan, project, catalog) -> EditPlan`.
  - `save_plan_file(project_id, "edit_plan.json", plan_dict)`.
- `app/services/agent_service.py` (LangChain orchestration):
  - Builds the LangChain runnable with the agent system prompt and optional
    SerpAPI tool wrappers (tools are only used by the agent during analysis,
    never as a replacement for the JSON output).
- `app/services/moviepy_service.py`:
  - `build_composition(project, approved_items) -> CompositeVideoClip`:
    - Base video from the current source.
    - Apply each approved item at its timestamps:
      - background image full screen (`ImageClip` resized)
      - foreground image/video (`with_position`, `resized`)
      - text overlays (`TextClip`)
    - Apply item effects and template/resource effects via `apply_effect`.
    - Compose audio with `CompositeAudioClip` (original audio, music, SFX).
  - `render_final(project, composition, output_path)`:
    - `write_videofile` with export settings.
    - Update job progress; close clips in `finally`.
- `app/services/editing_service.py`:
  - `execute_editing(project_id, approved_item_ids)` — resolves resources,
    builds composition, renders, updates project step/status.
- `app/services/job_service.py` — reused.
- `app/routers/process.py` — add:
  - `POST /api/projects/{projectId}/edit/start` → `EDIT_ANALYSIS` job.
  - `GET /api/projects/{projectId}/edit/status` → job status.
  - `GET /api/projects/{projectId}/edit/result` → proposed items with
    resources/effects for review.
  - `GET /api/projects/{projectId}/edit/plan` → saved `edit_plan.json`.
  - `POST /api/projects/{projectId}/edit/review` body
    `{ items: [{ projectTemplateId, approved, removed }] }` → save review.
  - `POST /api/projects/{projectId}/edit/apply` → `EDIT_RENDER` job.

Error handling:
- SerpAPI failure or no results → warning in job message; continue with
  remaining resources.
- Download failure → mark that assignment failed in the review payload.
- LLM or JSON parse failure → retry twice; then job `ERROR`.
- MoviePy render failure → job `ERROR`; keep source intact.
- Missing pre-edited source → 400 `PRE_EDIT_REQUIRED`.

### Frontend

Files and responsibilities:
- `core/models/edit-plan.ts` — `EditPlan`, `EditItem`, `ResourceAssignment`.
- `core/services/process.service.ts` — add `startEdit()`, `getEditStatus()`,
  `getEditResult()`, `getEditPlan()`, `reviewEdit()`, `applyEdit()`.
- `features/creating/edit/edit-process.component.ts`:
  - "Start Editing" button.
  - Progress phases: "Analyzing content", "Searching media assets",
    "Preparing edit plan".
  - Review screen:
    - Card per proposed item showing:
      - template name and type badge
      - timecode range (`start - end`)
      - the item `reason`
      - resource previews: Video.js for videos, `<img>` for images,
        HTML5 audio for audio; text overlays shown as text
      - effect chips
    - Approve / Remove toggle per item.
  - "Apply Approved Edits" button → render progress percentage.
  - On success: snackbar and "Next" → Job Done.
  - Error handling with retry.
- Update `ViewWorkComponent`:
  - Render `EditProcessComponent` for the editing stage.
  - Highlight the "Editing Process" stepper step.

### Completion Status

STATUS: NOT DONE
```

---

## Step 10. Job Done

### Description

Implement the **4. Job Done** component of the CREATING WORK FLOW.

Purpose:
- Finalize the video creation workflow.
- Show completion status.
- Provide final video preview (Video.js), download, and output management.
- Show job history and completion/error notifications.
- Clean up temporary resources.

Business rules:
- The project must be in step 2 (editing done) before this step is shown; after
  finalization step becomes 3 and status `DONE`.
- The final video is the project's current `source_file` (last generated file).
- The final video must be streamable with HTTP Range support for Video.js.
- The Recent Projects list must show completed jobs with a DONE badge and allow
  reopening the result screen.
- Temporary resources (project `temp` folder) can be cleaned up without deleting
  source, processed, assets, exports, or transcripts.

Dependencies:
- Step 9 (final video rendered).

### Database

Update `tblProject`:
- `step = 3`
- `status = 'DONE'`
- `updated_at`

Update `tblJob`:
- Final job status remains `SUCCESS` (set by Step 9 rendering).

Required database operations:
- Read project by id.
- Update project step/status.
- List projects for job history (already available via `GET /api/projects`).

### Backend

Files and responsibilities:
- `app/routers/result.py`:
  - `POST /api/projects/{projectId}/complete` → validates step 2 is done; sets
    step 3 and status DONE; returns the finalized project.
  - `GET /api/projects/{projectId}/result` → `{ project, finalFile: { name, size,
    duration, width, height, url, posterUrl } }`.
  - `GET /api/projects/{projectId}/file` → streams the final video with
    `Content-Type: video/mp4` and Range support (use Starlette `FileResponse`
    or implement manual Range handling if needed).
  - `GET /api/projects/{projectId}/poster` → serves the poster image.
  - `POST /api/projects/{projectId}/cleanup` → deletes the contents of the
    project `temp` folder only; returns freed space or success message.
- `app/services/storage_service.py`:
  - `cleanup_temp(project_id)` — safely deletes only `temp/*`.
  - `get_file_info(path) -> { size, name }`.

Error handling:
- Missing project → 404.
- Missing final file → 404 `FINAL_FILE_NOT_FOUND`.
- Cleanup failure → 500 `CLEANUP_ERROR` (non-fatal; frontend shows warning).

### Frontend

Files and responsibilities:
- `core/services/result.service.ts`:
  - `complete(projectId)`
  - `getResult(projectId)`
  - `getFileUrl(projectId)` (for Video.js source and download)
  - `getPosterUrl(projectId)`
  - `cleanup(projectId)`
- `features/creating/job-done/job-done.component.ts`:
  - Opening the step only restores the state of the last render; the final
    render is started explicitly with the "Start the final render" button (no
    auto-start).
  - Success state with a completion checkmark and "Your video is ready".
  - Video.js player configured with the final file URL and poster.
  - Metadata display: duration, resolution, file size.
  - "Download" button (anchor with `download` attribute pointing to the file
    URL).
  - "Clean temporary files" button (calls cleanup; shows result).
  - "Start New Project" button → creates a new project flow (navigate to
    `/project/new`).
  - "Back to Home" button → navigates to `/` (Recent Projects).
- Update `RecentProjectsComponent`:
  - Show a DONE badge for projects with step 3.
  - Clicking a DONE project navigates to `/project/:id` and renders the
    `JobDoneComponent`.
- Update `ViewWorkComponent`:
  - Render `JobDoneComponent` for step 3.
  - Highlight the "Job Done" stepper step.
  - "Next" button on the Editing step to advance to "Job Done".
- Error and completion notifications via snackbar.

### Completion Status

STATUS: DONE

---

## 10. External Integrations Summary

| Integration | Responsibility | Env vars |
|---|---|---|
| OpenAI API | LLM analysis via LangChain `ChatOpenAI` | `OPENAI_API_KEY` |
| DeepSeek API | LLM analysis via LangChain `ChatDeepSeek` (or OpenAI-compatible endpoint) | `DEEPSEEK_API_KEY` |
| Whisper | Local audio transcription with word timestamps | `WHISPER_MODEL` (default `base`) |
| SerpAPI | Search images/videos/audio for `PROMPT_*` resources; first best result downloaded to project assets | `SERPAPI_API_KEY` |
| MoviePy v2 | All video processing, effects, composition, rendering | — |
| ffmpeg | Required binary for MoviePy and Whisper | — |

---

## 11. Shared Components and Reusable Services

The following are shared and MUST be reused across steps (do not duplicate):

- `app/services/storage_service.py` — folders, file saving, cleanup (Steps 1, 4,
  6, 9, 10).
- `app/services/media_service.py` — metadata extraction, poster generation
  (Steps 6, 8, 9).
- `app/services/llm_service.py` — LangChain model factory (Steps 2, 8, 9).
- `app/services/job_service.py` — background jobs and progress (Steps 8, 9).
- `app/effects/list_effects.py` — effect catalog (Steps 5, 8, 9).
- `app/effects/moviepy_effects.py` — effect engine (Steps 5, 8, 9).
- `app/services/serpapi_service.py` — SerpAPI search/download (Step 9).
- Frontend `ApiService`, `NotificationService`, `ProjectService` (all steps).
- Frontend `ViewWorkComponent` workflow shell (Steps 1, 6-10).

---

## 12. Final Acceptance Criteria (All Steps)

1. The Angular frontend runs and communicates with the FastAPI backend.
2. The SQLite database contains all tables defined in section 5 after all steps.
3. A user can configure agents, template groups, templates, resources, and
   effects through the CONFIGURATION WORK FLOW.
4. A user can upload a video, select a template group, configure process
   settings, run pre-editing, review suggestions, run editing, review media
   additions, and receive a final video.
5. Pre-editing uses Whisper transcription and AI analysis; produces an
   intermediate video; updates `tblProject.step = 1`.
6. Editing uses LangChain + SerpAPI + MoviePy; produces a final video; updates
   `tblProject.step = 2`.
7. Job Done provides preview (Video.js), download, history, and cleanup; updates
   `tblProject.step = 3`.
8. Every step's Completion Status is maintained in this document.
```

---

**Instructions for the AI coding agent (per the requirements):** before each development session, read this document, find the first step with `STATUS: NOT DONE`, implement only that step across database/backend/frontend, then change its status to `STATUS: DONE` and stop.
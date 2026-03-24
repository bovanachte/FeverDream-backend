# Project Structure Documentation

## Overview
This is a FastAPI-based Fever Monitoring Backend designed to track pediatric fever patterns, medication effectiveness, and provide alerts to parents. The system uses SQLAlchemy (async) for database operations, Firebase for authentication, and APScheduler for automated tasks.

---

## Run with:
```bash 
# go to project root and run:
uvicorn app.main:app --reload
# if the above fails (module not found or similar) try:
$env:PYTHONPATH="./app"; uvicorn app.main:app --reload

```


## Root Level Files

### `main.py`
- **Purpose**: FastAPI application entry point
- Initializes the FastAPI app with CORS middleware, sets up application lifespan hooks (startup/shutdown), includes all domain routers with authentication dependencies, and starts/stops scheduled tasks (fever profile analysis, unlinked children cleanup).
- Defines the public registration endpoint directly: `POST /api/v1/parents/`
- Protects all other routes with Firebase token verification

### `config.py`
- **Purpose**: Application configuration and settings management
- **Key Responsibilities**:
  - Define `Settings` class with environment variables
  - Configure database URL, secret key, project name
  - Set CORS origins, chatbot API URL, port
  - Handle Firebase credentials JSON
  - Cache settings via `@lru_cache()` decorator

### `dependencies.py`
- **Purpose**: Dependency injection and authentication
- **Key Responsibilities**:
  - Initialize Firebase Admin SDK from credentials
  - Define `verify_firebase_token()` dependency for route protection
  - Handle token validation errors (expired, revoked, invalid)
  - Verify and decode Firebase ID tokens

### `base_class.py`
- **Purpose**: SQLAlchemy base declarative class
- **Key Responsibilities**:
  - Define `Base` class with `AsyncAttrs` and `DeclarativeBase`
  - Add timestamp fields (`date_created`, `date_modified`) to all models
  - Use server-side defaults and auto-update for timestamps

### `session.py`
- **Purpose**: Database session management
- **Key Responsibilities**:
  - Create async SQLAlchemy engine from `DATABASE_URL`
  - Configure async sessionmaker with `AsyncSession`
  - Define `lifespan()` context manager for app startup/shutdown
  - Create database tables on startup via `Base.metadata.create_all()`
  - Provide `get_db()` dependency for per-request sessions
  - Handle session commit/rollback on exceptions

### `requirements.txt`
- **Purpose**: Python project dependencies
- **Key Libraries**:
  - `fastapi` - Web framework
  - `sqlalchemy[asyncio]` - Async ORM
  - `asyncpg` - PostgreSQL async driver
  - `pydantic` - Data validation
  - `firebase-admin` - Firebase integration
  - `apscheduler` - Task scheduling
  - `httpx` - HTTP client for async requests
  - `pytest`, `pytest-asyncio` - Testing

### `.env`
- **Purpose**: Environment variable configuration
- Contains sensitive settings such as `DATABASE_URL`, `SECRET_KEY`, `FIREBASE_CREDENTIALS_JSON`, and `CHATBOT_API_URL`. This file should be kept secure and not committed to version control.

---

## Domain Folders

Each domain folder represents a business entity and typically contains:
- `models.py` - SQLAlchemy ORM models
- `schemas.py` - Pydantic request/response schemas
- `crud.py` - Database CRUD operations
- `router.py` - FastAPI endpoints
- `service.py` - Business logic (where needed)

### `domains/parents/`
**Purpose**: Parent profile management

#### `models.py`
- `ParentProfile` model with fields: `user_id`, `user_email`, `name`, `phone`, `about_me`, `fcm_token`
- Many-to-many relationship with `Child` via `child_parent_links` table
- One-to-one relationship with `ParentSettings`

#### `schemas.py`
Defines schemas for creating, updating, and responding with parent profile data. The response schema includes a nested list of child summaries.

#### `crud.py`
- `create_parent_profile()` - Insert new parent with eager-loaded children
- `get_parent_profile_by_userid()` - Lookup parent by Firebase user_id

#### `router.py`
- `GET /api/v1/parents/profile/{user_id}` - Get parent by Firebase user_id
- `GET /api/v1/parents/{parent_id}` - Get parent by database ID
- `PUT /api/v1/parents/{user_id}/fcm-token` - Register or update FCM push token
- `PATCH /api/v1/parents/{parent_id}` - Update parent profile fields
- `DELETE /api/v1/parents/{parent_id}` - Delete parent and handle orphaned children
- `GET /api/v1/parents/unlinked-children/list` - List all children currently marked for deletion
- `DELETE /api/v1/parents/{parent_id}/children/{child_id}` - Unlink a specific child from a parent; if the child has no remaining parents it is marked for deletion with a configurable grace period

#### `deletion_service.py`
- `delete_parent_and_handle_children()` which deletes a parent and marks any children with no remaining parents as unlinked with a grace period.
- `check_and_restore_unlinked_children()` which clears the unlinked status for children that have since been re-linked to another parent.

---

### `domains/children/`
**Purpose**: Child profile management and parent-child linking

#### `models.py`
- `Child` model with fields: `name`, `date_of_birth`, `medical_history`, `code`
- Many-to-many relationship with `ParentProfile`
- One-to-many relationships with `Sensor` and `Event`

#### `schemas.py`
Includes schemas for creating (with optional parent_ids), updating, linking (code + parent_id), and responding with child data including a nested list of parent summaries.

#### `crud.py`
Handles child creation with auto-generated codes (format: `CHILD-{id}-{first 3 letters}`), lookup by ID or code, listing children for a parent, updating fields, linking a child to a parent by code, and unlinking a child from a specific parent.

#### `router.py`
- `POST /api/v1/children` - Create new child
- `GET /api/v1/children/{child_id}` - Get child by ID
- `GET /api/v1/children/parents/{parent_id}/children` - List all children linked to a parent
- `PATCH /api/v1/children/{child_id}` - Update child fields
- `POST /api/v1/children/link` - Link an existing child to a parent using their unique code

---

### `domains/events/`
**Purpose**: Track child health events such as medication administrations, seizures, and general notes

#### `models.py`
Defines `Event` with a type field (medication/seizure/note), `occurred_at`, optional `description` and `temperature`, and type-specific fields for medication name/dose and seizure duration.

#### `schemas.py`
Includes schemas for creating and updating events, with the type field constrained to valid literals. The response schema includes timestamps.

#### `crud.py`
Provides standard CRUD operations. Events for a child are retrieved ordered by `occurred_at` descending.

#### `router.py`
- `POST /api/v1/events/` - Create event
- `GET /api/v1/events/{event_id}` - Get event by ID
- `GET /api/v1/events/child/{child_id}` - List events for a child (with configurable limit)
- `PATCH /api/v1/events/{event_id}` - Update event
- `DELETE /api/v1/events/{event_id}` - Delete event

---

### `domains/sensors/`
**Purpose**: Manage temperature sensor hardware registration

#### `models.py`
Defines `Sensor` with fields for `name`, `hardware_id`, `placement`, and `is_active`. Linked to a child via a nullable foreign key (SET NULL on delete).

#### `schemas.py`
Includes schemas for creating, updating, and responding with sensor data. A validator ensures `is_active` defaults to `False` if null.

#### `crud.py`
Standard CRUD plus a lookup by `hardware_id` used to prevent duplicate registrations.

#### `router.py`
- `POST /api/v1/sensors/` - Register sensor (rejects duplicates by hardware_id)
- `GET /api/v1/sensors/{sensor_id}` - Get sensor by ID
- `GET /api/v1/sensors/child/{child_id}` - List sensors assigned to a child
- `PATCH /api/v1/sensors/{sensor_id}` - Update sensor details
- `DELETE /api/v1/sensors/{sensor_id}` - Delete sensor

---

### `domains/temperature/`
**Purpose**: Temperature reading ingestion, classification, and alert triggering

#### `models.py`
Defines `TemperatureReading` with `value` (Celsius), `range_status`, `status` (trend), and `recorded_at`. Linked to both a child and an optional sensor.

#### `schemas.py`
Includes schemas for creating a reading and responding. Both `range_status` and `status` are stored separately to distinguish range classification from trend classification.

#### `service.py`
- `classify_range()` - Assigns a range label based on thresholds: hypothermia (<36), low, normal, fever, high fever (>=39)
- `classify_trend()` - Calculates temperature rate of change (degrees/hour) across the recent window and assigns a trend label such as rapidly rising, dropping slowly, or stable
- `process_new_reading()` - Fetches the previous 60 minutes of readings, runs both classifiers, and returns whether an alert should be sent
- `trigger_fever_alert()` - Looks up all parents of the child, filters those with push notifications enabled and a valid FCM token, and dispatches a multicast push notification via Firebase

#### `crud.py`
Provides functions to insert a reading, retrieve the latest readings (up to 500), and retrieve all readings within a specified hour range.

#### `router.py`
- `POST /api/v1/temperature/` - Create reading (triggers alert check and classification automatically)
- `GET /api/v1/temperature/child/{child_id}` - List readings for a child, with an optional `range_hours` query parameter to filter to a recent time window

---

### `domains/fever_profile/`
**Purpose**: Analyze and store fever pattern statistics over a configurable time period

#### `models.py`
- `FeverProfile` model with fields: `child_id`, `peak_fever_start_hour`, `peak_fever_end_hour`, `peak_fever_frequency`
- JSON fields: `hourly_fever_distribution`, `medication_effectiveness`
- Aggregate fields: `total_fever_episodes`, `avg_fever_duration_minutes`, `highest_recorded_temp`
- Tracking: `last_analyzed`, `analysis_period_days`
-
#### `schemas.py`
- `FeverProfileBase` - Base profile fields
- `FeverProfileResponse` - Response with id and timestamps
- `FeverProfileAnalysisRequest` - Request for analysis with child_id, period_days, threshold
- Helper schemas: `HourlyDistribution`, `MedicationEffectiveness`, `MedicationImpactAnalysis`

#### `service.py`
- `analyze_fever_profile()` - Main analysis function (30 days default)
  - `_analyze_hourly_distribution()` - Calculate fever % per hour
  - `_find_peak_fever_period()` - Find 4-hour window with highest fever frequency
  - `_analyze_medication_effectiveness()` - Track medication impact on temperature drop
  - `_calculate_overall_statistics()` - Count episodes, duration, highest temp
- Helper functions: `_find_closest_reading_before()`, `_find_temperature_drop_after()`

#### `crud.py`
- `get_or_create_fever_profile()` - Get existing or create new profile
- `get_fever_profile()` - Retrieve profile by child_id
- `update_fever_profile_analysis()` - Run analysis and update all profile fields
- `delete_fever_profile()` - Delete profile


#### `router.py`
- `GET /api/v1/fever-profile/child/{child_id}` - Get current fever profile
- `POST /api/v1/fever-profile/analyze` - Run analysis with a full request body
- `POST /api/v1/fever-profile/child/{child_id}/refresh` - Re-run analysis with query parameters for period and threshold
- `DELETE /api/v1/fever-profile/child/{child_id}` - Delete fever profile
- Scheduler endpoints:
  - `GET /api/v1/fever-profile/scheduler/status` - Get current scheduler status and next run time
  - `POST /api/v1/fever-profile/scheduler/switch-mode` - Switch between daily and weekly analysis mode
  - `POST /api/v1/fever-profile/scheduler/trigger-now` - Manually trigger an immediate analysis run

---

### `domains/last_week_fever/`
**Purpose**: Lightweight 7-day summary of fever-related metrics for quick display

#### `models.py`
Defines `LastWeekFever` with one record per child storing `fever_day_count`, `max_temp`, `min_temp`, `seizure_count`, `medication_count`, and `last_updated`.

#### `schemas.py`
Single response schema with all summary fields and timestamps.

#### `service.py`
`build_last_week_data()` queries the last 7 days of temperature readings and events. It counts distinct calendar days where at least one reading crossed the fever threshold, finds min/max temperatures, and counts seizure and medication events using a grouped SQL query.

#### `crud.py`
Provides a get function and a refresh function that recalculates the summary and upserts the record.

#### `router.py`
- `GET /api/v1/last-week-fever/child/{child_id}` - Get the stored 7-day summary
- `POST /api/v1/last-week-fever/child/{child_id}/refresh` - Recalculate and update the summary

---

### `domains/parent_settings/`
**Purpose**: Per-parent preferences and alert threshold configuration

#### `models.py`
Defines `ParentSettings` with one record per parent. Fields cover preferred language, temperature unit, push notification toggle, quiet hours, repeat alert preference, temperature alert thresholds (attention, fever, high fever, low), and toggles for rapid rise/drop alerts.

#### `schemas.py`
Includes base, create, update (all fields optional), and response schemas. Defaults are set for all fields so a newly created settings record is immediately usable.

#### `crud.py`
Provides get-or-create (returns defaults if no settings exist yet), lookup by parent `user_id`, and a standard update function.

#### `router.py`
- `GET /api/v1/parents/settings/{user_id}` - Get settings (creates defaults if first access)
- `PATCH /api/v1/parents/settings/{user_id}` - Update one or more settings fields

---

### `domains/unlinked_children/`
**Purpose**: Track and clean up children who have no linked parents

#### `model.py`
Defines `UnlinkedChild` which records when a child was unlinked and when it is scheduled for deletion. Exposes `days_until_deletion` and `is_ready_for_deletion` as computed properties.

#### `schemas.py`
Response schema that includes the child name (resolved from the relationship) and days remaining before deletion.

#### `crud.py`
- `mark_child_as_unlinked()` - Create unlinked record with grace period
- `remove_unlinked_status()` - Remove unlinked status when re-linked
- `get_unlinked_children_ready_for_deletion()` - Get children past grace period
- `get_all_unlinked_children()` - Get all unlinked children
- `delete_unlinked_child()` - Hard delete child record

#### `scheduler.py`
- `UnlinkedChildrenCleanupScheduler` class:
  - `cleanup_unlinked_children()` - Daily task to restore re-linked children and delete expired ones
  - `start()` - Start scheduler (runs daily at 23:59)
  - `stop()` - Stop scheduler
  - `run_now()` - Manual trigger
- Global functions: `get_cleanup_scheduler()`, `start_cleanup_scheduler()`, `stop_cleanup_scheduler()`, `trigger_manual_cleanup()`

---

### `domains/chatbot/`
**Purpose**: Proxy integration with an external chatbot service for parent support

#### `router.py`
- `POST /api/v1/chatbot/message` - Send a message (proxied to external chatbot API)
- `GET /api/v1/chatbot/conversation/{conversation_id}` - Retrieve conversation history
- `GET /api/v1/chatbot/user/{user_id}/conversations` - List all conversations for a user
- `DELETE /api/v1/chatbot/conversation/{conversation_id}` - End and delete a conversation

---

## Services Folder

### `services/fever_profile_scheduler.py`
- `FeverProfileScheduler` class:
  - Supports "daily" (23:59 every day) and "weekly" (Sunday 23:59) modes
  - `analyze_all_active_children()` - Batch analyze all children with recent data
  - `refresh_all_last_week_fever()` - Batch refresh last-week summaries
  - `_get_active_children()` - Find children with readings in past 7 days
  - `start()`, `stop()`, `switch_mode()`, `run_now()` - Scheduler control
- Global functions: `get_scheduler()`, `start_scheduler()`, `stop_scheduler()`, `switch_scheduler_mode()`, `trigger_manual_analysis()`

### `services/chatbot_client.py`
`ChatbotClient` wraps `httpx.AsyncClient` to communicate with the external chatbot API. Provides async methods for sending messages, retrieving conversations, listing a user's conversations, and ending a conversation.

### `services/fcm_service.py`
- `_init_firebase()` - Initialize Firebase Admin SDK from credentials
- `send_fcm_multicast()` - Send push notifications to multiple FCM tokens
- Used by temperature service to notify parents of alerts
---

## Summary Table

| Component | Purpose | Key Entities |
|-----------|---------|--------------|
| Parents | User account management | ParentProfile, ParentSettings |
| Children | Child profile and parent relationships | Child, parent-child linking |
| Events | Track medications and seizures | Event (medication/seizure/note) |
| Sensors | Hardware device registration | Sensor (BLE MAC, etc.) |
| Temperature | Reading ingestion and alerts | TemperatureReading, alert logic |
| Fever Profile | Pattern analysis over configurable period | Peak hours, medication effectiveness |
| Last Week Fever | Quick 7-day summary | Fever days, min/max temps |
| Parent Settings | User preferences and thresholds | Alert settings, temperature units |
| Unlinked Children | Orphan deletion management | Grace period, cleanup scheduler |
| Chatbot | Parent support integration | External API proxy |

---

## Authentication and Authorization
- All routes (except registration) require valid Firebase ID token in `Authorization: Bearer {token}` header
- Firebase token verification happens via `verify_firebase_token()` dependency in `dependencies.py`
- Token validation covers: expiration, revocation, signature validation
-
## Database
- **Type**: PostgreSQL (async via asyncpg)
- **ORM**: SQLAlchemy 2.0+ with async support
- **Migrations**: Alembic (if configured)

## Scheduling
- **Library**: APScheduler (AsyncIOScheduler)
- **Tasks**:
  1. Fever profile analysis (daily or weekly at 23:59)
  2. Last-week fever refresh (daily at 23:59)
  3. Unlinked children cleanup (daily at 23:59)

## External Integrations
- **Firebase Admin SDK**: Token verification and FCM push notifications
- **Chatbot API**: External service proxied at a configurable URL (default `http://localhost:8001`)

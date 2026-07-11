# MapAutoRouting — School Transport Management System

## Overview

MapAutoRouting is a **School Transport Management System** — a web application that lets schools manage student and staff bus transportation. It handles route planning, stop sequencing, passenger allocation, and daily boarding tracking through both a **desktop admin dashboard** and a **mobile-optimized web interface** for drivers, parents, and coordinators.

The system is configured for the **Qatar region** (timezone `Asia/Qatar`, sample data from Doha districts) but can be adapted to any location.

---

## What Problem Does It Solve?

- **Eliminates manual route planning** — automatically computes optimal stop sequences and drive times using real road data (Google Maps) or geometric approximation (haversine).
- **Reduces administrative burden** — auto-allocates students and staff to the best bus route based on zone, capacity, and proximity.
- **Provides real-time visibility** — parents track their child's bus ETA and boarding status; coordinators get a fleet-wide dashboard.
- **Enables mobile field operations** — drivers use a mobile web interface (no app install) to mark boarding check-ins.
- **Works with or without Google Maps** — gracefully falls back to pure-Python haversine math when no API key is configured.

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    MapAutoRouting                        │
│                                                         │
│  ┌──────────────┐    ┌──────────────┐                  │
│  │   Desktop     │    │   Mobile     │                  │
│  │  Dashboard    │    │   Web App    │                  │
│  │ (Bootstrap)   │    │ (Bootstrap)  │                  │
│  └──────┬───────┘    └──────┬───────┘                  │
│         │                   │                           │
│         └───────┬───────────┘                           │
│                 │                                       │
│         ┌───────┴────────┐                              │
│         │   Django Views  │                              │
│         │  (views.py +    │                              │
│         │   mobile_views) │                              │
│         └───────┬────────┘                              │
│                 │                                       │
│         ┌───────┴────────┐                              │
│         │   Services      │  Business logic layer       │
│         │  (services.py)  │                              │
│         └───────┬────────┘                              │
│                 │                                       │
│  ┌──────────────┼──────────────┐                       │
│  │              │              │                        │
│  ▼              ▼              ▼                        │
│ Models      Google Maps     Utils                      │
│ (ORM)      (maps.py)     (utils.py)                   │
│              + Cache                                    │
└─────────────────────────────────────────────────────────┘
```

**Stack:**
| Layer | Technology |
|-------|-----------|
| Backend | **Python 3.12+**, **Django 5.0.x** |
| Frontend (Desktop) | Bootstrap 5.3.3, Leaflet.js 1.9.4 (OpenStreetMap), vanilla JS |
| Frontend (Mobile) | Same stack + bottom-nav mobile UI |
| Database | **SQLite** (default, swappable via Django ORM) |
| Maps API | **Google Routes API** with **haversine fallback** |
| Cache | Django local memory cache (for Maps API responses) |
| Dependencies | `django-import-export`, `Pillow`, `django-environ`, `requests` |

---

## Directory Structure

```
MapAutoRouting/
├── .env.example                        # Environment variable template
├── manage.py                           # Django CLI entry point
├── requirements.txt                    # Python package dependencies
├── db.sqlite3                          # SQLite database (pre-loaded with sample data)
├── DOCUMENTATION.md                    # This file
│
├── config/                             # Django project configuration
│   ├── settings.py                     # Main settings (DB, apps, timezone, cache, API keys)
│   ├── urls.py                         # Root URL configuration
│   └── wsgi.py                         # WSGI entry for deployment
│
├── apps/                               # Django applications
│   ├── core/                           # Core: Zones & Locations
│   │   ├── models.py                   #   Zone, Location models
│   │   ├── maps.py                     #   Google Routes API client + haversine fallback
│   │   ├── utils.py                    #   Haversine distance, travel time, duration format
│   │   ├── admin.py                    #   Admin config
│   │   └── tests.py                    #   Unit tests
│   │
│   ├── accounts/                       # User profiles
│   │   ├── models.py                   #   StudentProfile, StaffProfile, DriverProfile
│   │   ├── admin.py                    #   Admin config
│   │   └── urls.py                     #   Login/logout URLs
│   │
│   └── transport/                      # Core business logic
│       ├── models.py                   #   Bus, Route, Waypoint, Assignment, BoardingLog (9 models)
│       ├── views.py                    #   Desktop views (8 views)
│       ├── mobile_views.py            #   Mobile views (6 views)
│       ├── services.py                 #   Business logic (sequencing, allocation, boarding)
│       ├── admin.py                    #   Admin config
│       ├── urls.py                     #   20 URL patterns
│       ├── tests.py                    #   507 lines of comprehensive tests
│       └── management/commands/
│           └── load_sample_data.py     #   Seed demo data command
│
├── frontend/templates/                 # HTML templates
│   ├── base.html                       # Desktop base (Bootstrap navbar)
│   ├── accounts/login.html             # Login page
│   ├── transport/                      # Desktop templates
│   │   ├── dashboard.html              #   Stats dashboard
│   │   ├── route_list.html             #   Route listing
│   │   ├── route_detail.html           #   Route detail with map
│   │   ├── route_sequence_manage.html  #   Drag-and-drop waypoint reorder
│   │   ├── student_transport_form.html #   Student enrollment
│   │   ├── staff_boarding_form.html    #   Staff allocation
│   │   └── staff_boarding_list.html    #   Staff assignment list
│   └── mobile/                         # Mobile templates
│       ├── base.html                   #   Mobile base (bottom nav bar)
│       ├── home.html                   #   Mobile home (role selection)
│       ├── parent.html                 #   Parent tracking view
│       ├── driver_route.html           #   Driver boarding view
│       └── coordinator.html            #   Coordinator monitor view
│
└── static/                             # Static assets
    ├── css/transport.css               #   Custom CSS (4 rules)
    └── js/route_sequencer.js           #   Leaflet map + drag-and-drop sorting
```

---

## Data Model

### Core Entities

```
Zone ──── has many ──── Location
  │                        │
  │                        ├── used by StudentTransportProfile
  │                        ├── used by StaffTransportProfile
  │                        └── used as Waypoint stops on Routes
  │
  └─── linked to Route

Route ──── has a ──── Bus ──── has a ──── Driver (DriverProfile)
  │
  ├── has ordered Waypoints (stops along the route)
  ├── has RouteAssignments (students)
  │      └── each has daily BoardingLogs
  └── has StaffRouteAssignments (staff)
         └── each has daily StaffBoardingLogs
```

### Models (`apps/transport/models.py`)

| Model | Key Fields | Purpose |
|-------|-----------|---------|
| `Bus` | registration_no, capacity, driver | A school bus with a driver |
| `Route` | name, code, bus, direction (pickup/dropoff), zone | A bus route with direction |
| `Waypoint` | route, location, sequence, type (pickup/dropoff/both), eta, distance | A stop along a route |
| `StudentTransportProfile` | student, location, zone, preferred times | A student's transport info |
| `RouteAssignment` | student_profile, route, pickup/dropoff waypoints + order | Links a student to a route |
| `BoardingLog` | assignment, date, pickup/dropoff status + time | Daily boarding record for a student |
| `StaffTransportProfile` | staff, location, zone, preferred times | A staff member's transport info |
| `StaffRouteAssignment` | staff_profile, route, waypoints, boarding_point, order | Links staff to a route |
| `StaffBoardingLog` | assignment, date, pickup/dropoff status + time | Daily boarding record for staff |

### Profile Models (`apps/accounts/models.py`)

| Model | Key Fields |
|-------|-----------|
| `StudentProfile` | user (OneToOne), student_id, grade, section, parent_phone |
| `StaffProfile` | user (OneToOne), staff_id, department, designation |
| `DriverProfile` | user (OneToOne), license_no, phone |

### Location Models (`apps/core/models.py`)

| Model | Key Fields |
|-------|-----------|
| `Zone` | name, code, center_lat, center_lng, is_active |
| `Location` | zone (FK), street_name, building_or_villa, latitude, longitude, address_label |

---

## How It Works

### 1. Route Setup (Admin Panel)

1. Create **Zones** (geographic areas like "Al Waab", "West Bay").
2. Create **Locations** (specific addresses with lat/lng coordinates).
3. Create **Buses** and assign **Drivers** (users with `DriverProfile`).
4. Create **Routes** (e.g., "Route A — Morning Pickup") with ordered **Waypoints** (stops).
5. The system can **recalculate** inter-stop distances and ETAs using Google Maps Routes API (or haversine fallback).

### 2. Passenger Enrollment (Desktop Dashboard)

**Manual Assignment:** Select a student/staff member and a route. The system creates an assignment and automatically sequences them by proximity to the route.

**Auto-Allocation:** The system scores every active route based on:
- **Zone match** — preferred route in the same zone
- **Capacity** — current passenger count vs bus capacity
- **Proximity** — distance from route's first waypoint to passenger's location

The lowest-scoring route wins, and the passenger is assigned and sequenced.

**Sequencing Algorithm:** A greedy nearest-neighbor approach — after each assignment, all passengers on that route are re-ordered by driving distance (using Google Maps or haversine), so the route always reflects the most efficient stop order.

### 3. Route Management (Desktop)

The **Route Sequence Manager** provides:
- **Drag-and-drop** waypoint reordering
- **Recalculate** distances and ETAs
- **Auto-sequence** passengers by proximity

### 4. Daily Operations (Mobile/Desktop)

**Driver View:**
- Driver logs in and sees their assigned route with stops and passenger list
- Daily boarding logs are auto-created if they don't exist
- Tap **Board** / **Absent** / **Reset** per passenger
- AJAX POST updates the record with status and timestamp

**Parent View:**
- Parent sees all linked children
- Each child shows: route, bus number, pickup order, ETA, boarding status, boarded time, and a mini map with stop location

**Coordinator View:**
- Fleet-wide summary: boarded / pending / absent / arrived counts
- Per-route cards with student/staff counts, first stop info, and status breakdowns

### 5. Google Maps Integration

- **`get_route_legs()`** — driving distance/time between consecutive waypoints
- **`get_distance_matrix()`** — origin-destination matrix for allocation scoring
- **`get_optimized_route_order()`** — Traveling Salesman Problem optimization
- **`get_route_geometry()`** — returns road-following coordinates for the route polyline (decoded from Google Routes API overview polyline)
- All API calls are **cached** (MD5 key, configurable TTL, default 300s)
- **Haversine fallback** — if the API key is missing or a call fails, the system uses great-circle distance and a simple nearest-neighbor algorithm. This enables fully offline operation.

### Road-Following Route Maps

Route maps no longer draw straight lines between stops. When a Google Maps API key is configured, the frontend calls `/transport/routes/<id>/geometry/` to fetch the actual road path and draws it on the Leaflet map. A faint dashed straight line remains visible as a fallback while the road geometry loads or if the API is unavailable.

---

## User Roles

| Role | Access |
|------|--------|
| **Admin / Staff** | Full desktop dashboard, route management, enrollment, auto-allocation |
| **Driver** | Mobile view: their assigned route, passenger list, boarding toggles |
| **Parent** | Mobile view: their children's transport status and boarding logs |
| **Coordinator** | Mobile view: aggregated monitoring of all active routes |

---

## Setup & Running

### Prerequisites
- Python 3.12+
- (Optional) Google Maps API key with Routes API enabled

### Quick Start

```bash
# 1. Clone the repository
git clone <repo-url>
cd MapAutoRouting

# 2. Create virtual environment & install dependencies
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 3. (Optional) Configure environment
cp .env.example .env
# Edit .env with your SECRET_KEY and GOOGLE_MAPS_API_KEY

# 4. Run migrations & load sample data
python manage.py migrate
python manage.py load_sample_data

# 5. Start the development server
python manage.py runserver

# 6. Open http://localhost:8000 in your browser
```

### Sample Data Credentials

The `load_sample_data` command creates these users:

| Username | Password | Role |
|----------|----------|------|
| `admin` | `admin123` | Superuser (full access) |
| `driver1` | `driver123` | Driver (bus driver) |
| `driver2` | `driver123` | Driver (bus driver) |
| `parent1` | `parent123` | Parent (linked to students) |
| `student1` – `student8` | `student123` | Students |
| `staff1` – `staff6` | `staff123` | Staff members |

### Environment Variables (.env)

| Variable | Default | Description |
|----------|---------|-------------|
| `DEBUG` | `True` | Django debug mode |
| `SECRET_KEY` | *(dev key)* | Django secret key |
| `ALLOWED_HOSTS` | `*` | Allowed hostnames |
| `GOOGLE_MAPS_API_KEY` | `""` | Google Routes API key (optional) |
| `GOOGLE_MAPS_CACHE_TIMEOUT` | `300` | API response cache TTL (seconds) |

---

## Key Files Explained

### Python Backend

| File | What It Does |
|------|-------------|
| `config/settings.py` | All Django settings: installed apps, database, timezone (`Asia/Qatar`), template paths, cache config, env vars |
| `config/urls.py` | Root URL routing: `/admin/`, `/accounts/`, `/transport/` |
| `apps/core/models.py` | Defines `Zone` and `Location` — the geographic foundation |
| `apps/core/maps.py` | Google Routes API client with caching, fallback to haversine. Functions: `get_route_legs()`, `get_distance_matrix()`, `get_optimized_route_order()`, `get_route_geometry()` |
| `apps/core/utils.py` | `haversine_distance()`, `estimate_travel_time_minutes()`, `format_duration()` |
| `apps/accounts/models.py` | `StudentProfile`, `StaffProfile`, `DriverProfile` — one-to-one extensions of Django User |
| `apps/transport/models.py` | 9 models: Bus, Route, Waypoint, StudentTransportProfile, RouteAssignment, BoardingLog, StaffTransportProfile, StaffRouteAssignment, StaffBoardingLog |
| `apps/transport/views.py` | 8 desktop views: dashboard, route list/detail, route sequence manager, enrollment forms, auto-allocation |
| `apps/transport/mobile_views.py` | 6 mobile views: home, parent tracking, driver route, driver detail, toggle boarding (AJAX), coordinator monitor |
| `apps/transport/services.py` | Business logic: `recalculate_route_waypoints()`, `auto_sequence_students()`, `auto_allocate_student_to_best_route()`, `get_boarding_summary()`, `toggle_boarding_status()` |
| `apps/transport/admin.py` | Admin registration for all transport models with search, filters, inlines |
| `apps/transport/management/commands/load_sample_data.py` | Seeds demo data: 4 zones, 12 locations, 2 buses, 2 routes, 8 students, 6 staff, assignments, and boarding logs |

### Frontend

| File | What It Does |
|------|-------------|
| `frontend/templates/base.html` | Desktop layout with Bootstrap navbar, Leaflet CSS/JS, message alerts |
| `frontend/templates/mobile/base.html` | Mobile layout with sticky header, bottom nav bar, touch-friendly styles |
| `frontend/templates/mobile/driver_route.html` | Driver's route with stop cards, student/staff lists, Board/Absent buttons |
| `frontend/templates/mobile/parent.html` | Parent's children tracking with route info, ETA, boarding status, mini map |
| `frontend/templates/mobile/coordinator.html` | Aggregated monitoring across all routes |
| `frontend/templates/transport/route_sequence_manage.html` | Drag-and-drop waypoint reordering with Leaflet map |
| `static/js/route_sequencer.js` | Leaflet map initialization, numbered color-coded markers, polyline, drag-and-drop sorting |
| `static/css/transport.css` | Minimal custom styles |

---

## Tests

The test suite covers:
- Haversine distance calculation
- Travel time estimation
- Route waypoint recalculation
- Student/staff assignment and sequencing
- Auto-allocation (zone matching, capacity limits)
- Boarding log operations (create, idempotent, summary, toggle)
- All desktop views (dashboard, route list/detail, sequence management, enrollment)
- All mobile views (home, parent, driver, coordinator, toggle boarding)

Run tests:

```bash
python manage.py test apps.core.tests apps.transport.tests
```

---

## URLs

### Desktop
| URL | View | Description |
|-----|------|-------------|
| `/transport/` | `dashboard` | Stats overview |
| `/transport/routes/` | `route_list` | All routes table |
| `/transport/routes/<id>/` | `route_detail` | Route detail with map |
| `/transport/routes/<id>/sequence/` | `route_sequence_manage` | Drag-and-drop reorder |
| `/transport/routes/<id>/geometry/` | `route_geometry_json` | Road-following route coordinates (JSON) |
| `/transport/students/enroll/` | `student_transport_form` | Student enrollment |
| `/transport/students/auto-allocate/<id>/` | `auto_allocate_student` | Auto-allocate a student |
| `/transport/staff/` | `staff_boarding_list` | Staff list |
| `/transport/staff/assign/` | `staff_boarding_form` | Staff assignment |

### Mobile
| URL | View | Description |
|-----|------|-------------|
| `/transport/mobile/` | `mobile_home` | Role selection |
| `/transport/mobile/parent/` | `mobile_parent` | Parent tracking |
| `/transport/mobile/driver/` | `mobile_driver_route` | Driver redirect |
| `/transport/mobile/driver/<route_id>/` | `mobile_driver_route_detail` | Driver boarding |
| `/transport/mobile/coordinator/` | `mobile_coordinator` | Coordinator monitor |
| `/transport/mobile/toggle-boarding/` | `mobile_toggle_boarding` | AJAX boarding toggle |

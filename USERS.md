# Users, Credentials & URLs

## All Users

| Username | Password | Role | Full Name |
|----------|----------|------|-----------|
| `admin` | `admin123` | Admin (superuser) | — |
| `driver1` | `driver123` | Driver | Mohammed Ali (BUS-001) |
| `driver2` | `driver123` | Driver | Ahmed Hassan (BUS-002) |
| `sara.ahmed` | `student123` | Student / Parent | Sara Ahmed |
| `omar.khalid` | `student123` | Student / Parent | Omar Khalid |
| `fatima.hassan` | `student123` | Student / Parent | Fatima Hassan |
| `ali.mohammed` | `student123` | Student / Parent | Ali Mohammed |
| `noor.ibrahim` | `student123` | Student / Parent | Noor Ibrahim |
| `yusuf.ali` | `student123` | Student / Parent | Yusuf Ali |
| `layla.salem` | `student123` | Student / Parent | Layla Salem |
| `hamad.abdulla` | `student123` | Student / Parent | Hamad Abdulla |
| `john.smith` | `staff123` | Staff | John Smith (Science) |
| `mary.jones` | `staff123` | Staff | Mary Jones (Mathematics) |
| `david.brown` | `staff123` | Staff | David Brown (English) |
| `lisa.wilson` | `staff123` | Staff | Lisa Wilson (Administration) |
| `james.lee` | `staff123` | Staff | James Lee (IT) |
| `anna.garcia` | `staff123` | Staff | Anna Garcia (Library) |

## Routes & Assignments

| Route | Code | Bus | Driver | Stops | Students | Staff |
|-------|------|-----|--------|-------|----------|-------|
| Route A — Morning Pickup | R-P-A | BUS-001 | driver1 | 6 | 5 | 3 |
| Route B — Morning Pickup | R-P-B | BUS-002 | driver2 | 6 | 3 | 3 |

## All URLs

### Authentication

| URL | Method | Description |
|-----|--------|-------------|
| `http://localhost:8080/accounts/login/` | GET/POST | Login page |
| `http://localhost:8080/accounts/logout/` | POST | Logout |

### Desktop Views (full dashboard)

| URL | Page Name | Description |
|-----|-----------|-------------|
| `http://localhost:8080/transport/` | Dashboard | Stats overview (buses, routes, students, staff) |
| `http://localhost:8080/transport/routes/` | Route List | All routes table |
| `http://localhost:8080/transport/routes/1/` | Route A Detail | Map, waypoints, assignments |
| `http://localhost:8080/transport/routes/2/` | Route B Detail | Map, waypoints, assignments |
| `http://localhost:8080/transport/routes/1/manage/` | Route A Sequence | Drag-and-drop waypoint reorder |
| `http://localhost:8080/transport/routes/2/manage/` | Route B Sequence | Drag-and-drop waypoint reorder |
| `http://localhost:8080/transport/enroll/` | Student Enrollment | Enroll student in transport |
| `http://localhost:8080/transport/staff/` | Staff List | Staff transport assignments |
| `http://localhost:8080/transport/staff/enroll/` | Staff Enrollment | Enroll staff in transport |
| `http://localhost:8080/admin/` | Django Admin | Full admin interface (admin only) |

### Mobile Views (touch-optimized)

| URL | Page Name | Best For |
|-----|-----------|----------|
| `http://localhost:8080/transport/mobile/` | Mobile Home | Role-based launchpad (all users) |
| `http://localhost:8080/transport/mobile/parent/` | Parent View | Students seeing their transport info |
| `http://localhost:8080/transport/mobile/driver/` | Driver View | Redirects to driver's assigned route |
| `http://localhost:8080/transport/mobile/driver/1/` | Route R-P-A Boarding | Driver boarding for Route A |
| `http://localhost:8080/transport/mobile/driver/2/` | Route R-P-B Boarding | Driver boarding for Route B |
| `http://localhost:8080/transport/mobile/coordinator/` | Coordinator Monitor | Fleet-wide boarding summary |

> **Note:** All mobile URLs also work without the `/transport/` prefix (e.g. `http://localhost:8080/mobile/`) due to the root URL include.

## Mobile View Screenshots

| Screenshot | View |
|------------|------|
| `mobile-home-admin.png` | Mobile home page (logged in as admin) |
| `mobile-parent-sara.png` | Parent view (logged in as sara.ahmed) |
| `mobile-driver-route1.png` | Driver route detail (Route A, before boarding) |
| `mobile-driver-after-board.png` | Driver route after boarding Sara Ahmed |
| `mobile-coordinator-view.png` | Coordinator fleet monitor |

## Starting the Server

```bash
cd /home/eza/MeshLogic/MapAutoRouting
.venv/bin/python manage.py runserver 0.0.0.0:8080
```

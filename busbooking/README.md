# Wayfarer Bus Booking

Wayfarer is a Flask bus-booking application. Passengers can find scheduled trips, choose an available seat, create a reservation, and view or cancel their bookings. It uses Flask, SQLAlchemy, Flask-Login, Flask-Migrate, and Flask-WTF.

> **Project status:** passenger booking, operator fleet management, and a platform admin dashboard are implemented. M-Pesa STK Push has been tested with mocked provider responses, but a live charge still requires valid Daraja credentials and a publicly reachable HTTPS callback URL. Refunds and production hardening are not implemented.

## What the system models

```text
User ── Passenger ── Booking ── Trip ── Route
  │                       │        │
  └── Operator ── Bus ── Seat     └── SeatAvailability
                          │
                          └── Booking

Booking ── Payment
Booking ── Ticket
```

- **User** stores login identity, a password hash, and a role.
- **Passenger** holds the traveler's profile and owns bookings.
- **Operator** represents a bus company; **Bus** belongs to an operator.
- **Route** holds origin/destination; **Trip** schedules a bus on a route.
- **Seat** is a physical seat on a bus. **SeatAvailability** tracks that seat for a specific trip.
- **Booking** reserves a passenger, trip, and seat together.
- **Payment** stores M-Pesa request identifiers, payment status, and receipt after verified callback. The payment gateway performs the charge.
- **Ticket** is created as pending and issued only after a successful Daraja callback and transaction-status query.

## Passenger journey

1. Register at `/auth/register` or log in at `/auth/login`.
2. Browse scheduled departures on `/` or search at `/search`. Search matches partial origin/destination names without case sensitivity and suggests locations already in the system.
3. Open a trip to review its route, schedule, operator, and fare.
4. Choose an available seat. The server checks availability again before reserving it.
5. The booking, pending payment, pending ticket, and seat reservation are saved together.
6. Submit a Safaricom number to send an M-Pesa STK Push.
7. The callback is checked against Daraja's STK query response; only a verified successful payment confirms the booking and issues its ticket.
8. Review the booking under `/bookings/`; cancel before payment to release the seat.

## Operator workflow

Operators can apply at `/auth/operator-register` with their company registration and account details. Applications remain inactive until an administrator reviews and approves them from the **Operator applications** section of `/admin/`; applicants cannot sign in to the operator workspace while pending. Passwords must be at least 12 characters. After approval, sign in to open `/operator/`. Operator accounts can update company contact and registration settings, add buses (which creates numbered seats), upload JPG/PNG/WebP vehicle photos (5 MB maximum), create shared routes, schedule trips for their own active buses, and view manifests for their own trips. Bus previews show the uploaded photo and generated seat layout. Creating a trip opens each active seat for passenger booking.

Trip schedule values are entered and displayed in UTC. Operators can only schedule buses belonging to their company, and manifest URLs check trip ownership before showing passenger contact information.

## Platform administrator

After initializing/seeding the database, create the first administrator from the project directory:

```bash
FLASK_APP=app venv/bin/python -m flask create-admin --username siteadmin --email admin@example.com
```

The command securely prompts for and confirms a password of at least 12 characters. The password is not placed in shell history or printed. The command refuses to create another administrator once one exists. Log in to open `/admin/`.

The admin overview provides platform totals, operator-company status, recent bookings, paid volume, and account suspension/reactivation controls. Simulated demo payments are excluded from paid-volume totals. The system-settings page reports whether email and payment configuration are present without showing secrets. Admins cannot suspend themselves or other admins from the dashboard. Suspended accounts are denied access on subsequent requests.

## Booking confirmation email

When payment succeeds (through a verified Daraja callback or the local demo simulation), the app sends a booking confirmation email to the passenger's account email. It includes the booking reference, route, departure date and time in UTC, seat, and ticket number. Email is sent after the booking transaction commits; an SMTP outage does not undo a successful payment or ticket, and is logged for the operator to investigate.

Configure `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USE_TLS` or `MAIL_USE_SSL`, and `MAIL_DEFAULT_SENDER` in the environment. If the SMTP server requires authentication, also set both `MAIL_USERNAME` and `MAIL_PASSWORD`. Do not commit real SMTP credentials. Without working SMTP settings, the booking still completes but no email can be delivered.

## Project layout

```text
app.py                    Application factory, extension setup, CLI, blueprint registration
config.py                 Environment-driven Flask and database configuration
extentions.py             Shared SQLAlchemy, LoginManager, and Migrate instances
models/                   SQLAlchemy model classes and relationships
blueprints/auth/           Registration, login, logout, and profile
blueprints/main/           Home page, search, trip detail
blueprints/booking/        Passenger reservation and cancellation workflow
blueprints/operators/      Operator fleet, route, schedule, and manifest workflow
blueprints/admin/           Platform overview, account controls, and system settings
blueprints/api/            Read-only JSON trip and seat availability endpoints
templates/                 Jinja pages, extending base.html
static/css/                Main and responsive visual styles
static/js/                 Optional progressive-enhancement scripts
demo_models.py             Demo data seeding and additive demo inventory
```

## Run locally

The project currently includes a local virtual environment. From the project directory:

```bash
venv/bin/python -m pip install -r requirements.txt
FLASK_APP=app venv/bin/python -m flask init-db
FLASK_APP=app venv/bin/python -m flask db stamp head
FLASK_APP=app venv/bin/python -m flask seed-demo
FLASK_DEBUG=1 venv/bin/python app.py
```

Open <http://127.0.0.1:5000/>.

Demo accounts:

```text
Passenger: jane / PassengerPass123!
Operator:  quickcoach / OperatorPass123!
```

**Warning:** `flask seed-demo` calls `db.drop_all()` before inserting data. It deletes every existing table and its data. Run it only against a disposable local database.

To add extra sample buses, routes, and departures without deleting or replacing existing records, run:

```bash
FLASK_APP=app venv/bin/python -m flask add-demo-trips
```

This repeatable command expects the `quickcoach` demo operator to exist (create it with `seed-demo` only on a disposable database). It adds four buses and seven upcoming trips the first time, then reports zero new trips on later runs. Search `/search` for routes such as Nairobi–Nakuru, Nairobi–Kisumu, or Mombasa–Nairobi; open **View trip** to review details before choosing a seat.

The default SQLite database is stored under Flask's `instance/` folder. To use a different database, set `SQLALCHEMY_DATABASE_URI` before starting Flask. Set `SECRET_KEY` to a new, private random value outside local development. `FLASK_DEBUG=1` is for local development only; never use debug mode on a public server.

## M-Pesa Daraja setup

The project sends STK Push requests and verifies callbacks through the Daraja STK Push Query endpoint. It never stores the consumer secret or passkey in the database.

1. Register an application in Safaricom's Daraja developer portal and obtain consumer credentials, a shortcode, and the matching passkey for the selected environment.
2. Copy `.env.example` to `.env` and fill in the values. The application does not load `.env` automatically. On Linux/macOS, load it in your terminal with `set -a; . ./.env; set +a` before running Flask.
3. Use `MPESA_ENVIRONMENT=sandbox` and sandbox credentials for testing.
4. Set `MPESA_CALLBACK_URL` to a public HTTPS URL ending in `/payments/mpesa/callback`. Daraja cannot call `localhost`; use an HTTPS staging deployment or a secure development tunnel.
5. Restart the Flask app after changing environment variables.
6. Use a provider-approved sandbox test number and complete the prompt. A successful callback and query marks the payment paid, changes the booking to confirmed, and issues the ticket.

The callback verifies the checkout identifier, transaction result, amount, and phone against the stored payment. If the callback and Daraja query cannot be reconciled, payment is deliberately left unresolved rather than being marked paid. `request_unknown` means the STK request timed out after submission may have reached Safaricom; do not retry until its result is reconciled.

**Do not use sandbox credentials in production.** Production requires Safaricom approval, production credentials, a real shortcode/passkey, a public HTTPS domain, monitoring, and an operator-supported refund process. A successful payment is not automatically refundable by this app.

### Local payment simulation

To develop without Daraja credentials, set `FLASK_DEBUG=1` and `MPESA_DEMO_MODE=1` in your local environment before starting the app. A clearly labeled button appears on pending bookings and simulates a successful payment so the confirmed-booking and ticket UI can be developed. It does not create an M-Pesa request, hosted payment link, or real charge. The route returns 404 unless both debug mode and the explicit demo flag are enabled. Leave `MPESA_DEMO_MODE=0` everywhere outside local development.

## Route reference

### HTML pages

| Method | URL | Purpose |
|---|---|---|
| GET | `/` | Upcoming scheduled trips |
| GET | `/search?origin=...&destination=...` | Search upcoming trips |
| GET | `/trips/<trip_id>` | Trip details |
| GET, POST | `/auth/register` | Create passenger account |
| GET, POST | `/auth/login` | Start login session |
| POST | `/auth/logout` | End login session |
| GET, POST | `/auth/profile` | View or update passenger profile |
| GET | `/bookings/` | Signed-in passenger booking history |
| GET, POST | `/bookings/new/<trip_id>` | Select and reserve a seat |
| GET | `/bookings/<booking_id>` | Booking, ticket, and payment details |
| POST | `/bookings/<booking_id>/cancel` | Cancel a booking and release its seat |
| POST | `/bookings/<booking_id>/pay` | Send a Daraja STK Push to a Kenyan mobile number |
| POST | `/bookings/<booking_id>/pay/demo` | Debug-only payment simulation; disabled unless explicitly enabled |
| POST | `/payments/mpesa/callback` | Receive and verify a Daraja payment callback |
| GET | `/operator/` | Operator-owned fleet, schedules, and latest bookings |
| GET, POST | `/operator/buses/new` | Add a bus and generate its seats |
| GET, POST | `/operator/routes/new` | Add a shared route |
| GET, POST | `/operator/trips/new` | Schedule a trip and open its seat inventory |
| GET | `/operator/trips/<trip_id>/bookings` | View the manifest for an operator-owned trip |
| GET, POST | `/operator/settings` | Update operator company identity and contact information |
| GET, POST | `/operator/buses/<bus_id>` | Manage an owned bus and view image/seat previews |
| GET | `/operator/buses/<bus_id>/image` | Serve an uploaded vehicle photo |
| GET | `/admin/` | Platform administration dashboard |
| GET | `/admin/settings` | Read-only system configuration status |
| POST | `/admin/accounts/<user_id>/toggle` | Suspend/reactivate a non-admin account |

### JSON API

| Method | URL | Purpose |
|---|---|---|
| GET | `/api/trips` | List upcoming scheduled trips |
| GET | `/api/trips/<trip_id>` | Get a trip |
| GET | `/api/trips/<trip_id>/availability` | List seat state for a trip |

## Database development

`flask init-db` creates missing tables for a fresh local database. It does not update tables that already exist. The `db stamp head` command in the fresh setup records that the latest schema was created by `init-db`.

For an existing database created before the M-Pesa tracking fields were added, apply the included migration:

```bash
FLASK_APP=app venv/bin/python -m flask db upgrade
```

For future schema changes, use Flask-Migrate:

```bash
FLASK_APP=app venv/bin/python -m flask db migrate -m "Describe schema change"
FLASK_APP=app venv/bin/python -m flask db upgrade
```

Run the backend web-flow tests with:

```bash
venv/bin/python -m unittest discover -s tests -v
```

## Important implementation notes

- `create_app(test_config=None)` creates an app and supports isolated test configuration.
- `extentions.py` creates extension instances once; the app factory binds each to the app with `init_app`.
- `models/__init__.py` imports all model classes so SQLAlchemy can register tables and relationships.
- Blueprints group endpoints by feature; `url_for("blueprint.endpoint")` avoids hard-coded route URLs.
- Flask-Login loads users through the `@login_manager.user_loader` callback in `models/user.py`.
- Passwords are stored as Werkzeug hashes, never as plaintext.
- Flask-WTF validates CSRF tokens on state-changing HTML forms.
- Forms are server-rendered and continue to work if the enhancement scripts are unavailable.
- A conditional database update prevents two requests from both reserving the same seat.

## Before public deployment

This is a development project, not a production-ready ticketing service. Before deploying publicly:

1. Configure HTTPS, a strong secret key, secure cookie flags, and a production WSGI server.
2. Add stronger validation, rate limiting, email verification, password recovery, and monitoring.
3. Implement a supported refund flow with Safaricom and the operator's cancellation policy.
4. Run test payments against the production onboarding process before accepting customer payments.

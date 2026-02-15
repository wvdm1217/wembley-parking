# Wembley Parking Requirements

## Project Overview
Refine the provided FastAPI template into a parking management application for an apartment complex. The system facilitates sharing parking spots between residents.

## Disclaimer & User Conduct
- **Unofficial System**: This application is not an official building management tool. It is a community initiative.
- **Neighborly Conduct**: Users are expected to act with goodwill and courtesy.
- **Responsibility**: Users are solely responsible for ensuring they have the necessary permissions to offer or use a parking spot. The system does not enforce legal ownership or building bylaws.

## Operational & Technical Requirements
- **Timezones**: All DateTimes must be stored and exchanged in **UTC**. The Frontend is responsible for converting to the user's local time.
- **Admin Access**: Superusers (Admin) must have full CRUD access to all ParkingSpots, Availabilities, and Bookings to resolve disputes or clean up data.
- **Audit Fields**: All main tables (`ParkingSpot`, `Availability`, `Booking`) must track `created_at` and `updated_at` timestamps for debugging/audit purposes.
- **Data Cleanup**: (Future) A periodic task to archive/delete past bookings and availability to keep the database performant.

## Core Features

### 1. User Management & Parking Spots
- **Account Structure**: Standard user accounts (based on existing template auth).
- **Access Control**: 
    - **Implicit Trust**: Internally, users are trusted.
    - **Registration Protection**: A shared **Building Code** (secret passphrase) is required during sign-up to prevent unauthorized public registrations.
- **Contact Info**:
    - **Phone Number**: Required field.
    - **Privacy**: Contact details are hidden by default. They are only revealed to the other party upon a confirmed booking.
- **Parking Spot Assignment**: 
    - Each user account is associated with **exactly one** parking spot.
    - **Editable**: Users can update their parking spot details (floor, number, description) at any time.
- **Parking Spot Attributes**:
    - **Floor**: Must be either `0` or `-1`.
    - **Bay Number**: A integer number.
    - **Description**: A text field for additional details (e.g., "Next to pillar", "Near elevator").

### 2. Availability Management (Offering a Spot)
- **Action**: Users can declare their parking spot as "Free" or "Available" for specific time periods.
- **Input**:
    - Start Date & Time
    - End Date & Time
    - **Granularity**: Time slots must be in **15-minute increments**.
- **Constraints**:
    - Users can only list their own spot.
    - Availability periods cannot overlap for the same spot.
    - **No Recurring Slots**: Availability is set for specific dates and times only (v1).

### 3. Booking Management (Taking a Spot)
- **Action**: Other users can book a parking spot that has been listed as available.
- **Search**: Users can search for available spots by time range.
    - **Logic**: Search results must return **Effective Availability**. This means taking the raw `Availability` windows and *subtracting* any existing `Active` bookings to show only the truly free time chunks.
- **Booking Rules**:
    - **Granularity**: Bookings must start/end on 15-minute intervals.
    - **Minimum Duration**: The minimum booking length is **30 minutes**.
    - **Partial Booking**: Allowed (e.g., owner lists 9am-5pm, user books 10am-12pm).
- **Process**:
    - User selects an available slot.
    - **Concurrency**: System must handle race conditions (e.g., two users booking the same slot simultaneously) using transactions or locking.
    - **Confirmation**: System confirms booking and reveals contact info to both parties.
    - **Gratitude Prompt**: UI should prompt the user to thank the spot owner.
- **Cancellation & Disputes**:
    - **Cancellation**: Users can cancel a booking at any time.
    - **Reporting**: No in-app reporting system. Issues are to be resolved personally using the provided contact info.
- **Constraints**:
    - A user cannot book their own spot.
    - **Validation**: A booking is only valid if:
        1.  It falls entirely within an `Active` Availability window.
        2.  It does **not overlap** with any other `Active` Booking for that spot.
    - **Notifications**: None for now.

## Data Model Requirements

### User
- Inherits from template (Email, Full Name, Active status, Superuser status).
- **Phone Number**: String (required).
- Relationship: One-to-One with `ParkingSpot`.

### ParkingSpot
- `id`: UUID (Primary Key).
- `owner_id`: ForeignKey to User (Unique constraint to ensure 1:1).
- `number`: Integer (Required).
- `floor`: Integer (Choice: 0, -1).
- `description`: String (Optional).
- `created_at`: DateTime (Audit).
- `updated_at`: DateTime (Audit).

### Availability
- `id`: UUID (Primary Key).
- `spot_id`: ForeignKey to ParkingSpot.
- `start_time`: DateTime.
- `end_time`: DateTime.
- `status`: Enum (ACTIVE, CANCELLED).
- `created_at`: DateTime (Audit).
- `updated_at`: DateTime (Audit).
- **Constraint**: Cannot be cancelled or deleted if there are any **Active** bookings associated with this slot.

### Booking
- `id`: UUID (Primary Key).
- `user_id`: ForeignKey to User (The borrower).
- `spot_id`: ForeignKey to ParkingSpot (Direct link for efficient queries).
- `availability_id`: ForeignKey to Availability (Links booking to the specific offer).
- `start_time`: DateTime.
- `end_time`: DateTime.
- `status`: Enum (ACTIVE, CANCELLED).
- `created_at`: DateTime (Audit).
- `updated_at`: DateTime (Audit).

## API Endpoint Requirements

### 1. User Profile
- `PATCH /users/me`
    - Update user details including **Phone Number**.

### 2. My Parking Spot (Owner Actions)
- `POST /parking-spots/`
    - Create/Register the user's parking spot.
- `GET /parking-spots/me`
    - Retrieve details of the user's own spot.
- `PATCH /parking-spots/me`
    - Update details (floor, number, description).

### 3. Availability (Owner Actions)
- `POST /availability/`
    - Create a new availability window.
- `GET /availability/me`
    - List all availability windows created by the user.
- `PATCH /availability/{availability_id}`
    - Update start/end times.
    - Constraint: Cannot update if it creates a conflict or if the new window excludes existing active bookings.
- `DELETE /availability/{availability_id}`
    - Cancel an availability window (Validates no active bookings exist).

### 4. Market / Search (Borrower Actions)
- `GET /availability/search`
    - Search for available spots.
    - params: `start_time`, `end_time`.
    - Returns: List of available periods matching the criteria.

### 5. Bookings
- `POST /bookings/`
    - Create a booking.
    - Input: `spot_id`, `start_time`, `end_time`.
- `GET /bookings/me`
    - List bookings made by the current user (Borrower view).
    - Includes Spot Owner's contact info.
- `GET /bookings/incoming`
    - List bookings made on the user's spot (Owner view).
    - Includes Borrower's contact info.
- `PATCH /bookings/{booking_id}`
    - Update start/end times.
    - Constraint: Must fall within availability and not overlap with other bookings.
- `DELETE /bookings/{booking_id}`
    - Cancel a booking.

## Observability & Metrics

### Prometheus Metrics
The application should expose a `/metrics` endpoint for Prometheus scraping.

#### Business Metrics
- **Spot Stats**:
    - `parking_spots_total` (Gauge): Total number of registered parking spots.
    - `users_total` (Gauge): Total number of registered users.
- **Booking Activity**:
    - `bookings_created_total` (Counter): Cumulative count of successful bookings.
    - `bookings_cancelled_total` (Counter): Cumulative count of user cancellations.
    - `active_bookings` (Gauge): Number of bookings currently in valid/active state for future/present.
- **Availability**:
    - `availability_slots_created_total` (Counter): Total availability windows created.
    - `current_available_slots` (Gauge): Number of spots currently capable of receiving a booking.
    - `parking_utilization_rate` (Gauge): % of available time currently booked (optional, computed).

#### System Metrics
- Standard HTTP metrics (latency, error rates, request counts) via middleware (e.g., `prometheus-fastapi-instrumentator`).

## Deployment & Infrastructure

### Kubernetes & Helm
The application will be deployed to a Kubernetes cluster using a custom Helm Chart.

- **Artifact Registry**: All artifacts (Docker images, Helm charts) will be published to **GitHub Container Registry (ghcr.io)**.
- **CI/CD**: GitHub Actions pipelines will handle building, testing, and publishing.

### Helm Chart Components
The chart must include templates for:
1.  **Backend**:
    - `Deployment`: FastAPI app.
    - `Service`: ClusterIP on port 80/8080.
    - `ConfigMap`/`Secret`: Env vars (DB connection, usage of Building Code, etc.).
    - `Migration Job`: Hook to run Alembic migrations on upgrade.
2.  **Frontend**:
    - `Deployment`: Nginx serving the built Vite app.
    - `Service`: ClusterIP on port 80.
3.  **Networking (Ingress)**:
    - `Ingress`: Configured for **Traefik**.
    - **Cloudflare Tunnel**: Configuration acts as the entry point (likely communicating with Traefik via IngressRoute or standard Ingress). The chart should expose the necessary annotations or Ingress class for Traefik.
4.  **Monitoring**:
    - `ServiceMonitor`: Custom resource for **kube-prometheus-stack** to scrape the backend `/metrics` endpoint.

### Images
- `wembley-parking-backend`: Python/FastAPI image.
- `wembley-parking-frontend`: Node/Nginx image (multi-stage build).

### Database & Storage
- **In-Cluster PostgreSQL**: The Helm chart must deploy a PostgreSQL database (likely via dependency or StatefulSet).
- **Storage**:
    - **Data**: PersistentVolumeClaim (PVC).
    - **Backups**: PersistentVolumeClaim (PVC).
- **Backup Strategy**:
    - **Frequency**: Daily.
    - **Mechanism**: A CronJob that dumps the DB and stores it to the Backup PVC.
    - **Retention**: Keep backups for 7 days.

### Email & Notifications
- **Development**: Uses **MailCatcher** (already in template) to trap emails locally.
- **Production**: 
    - **Requirement**: A real SMTP server (SendGrid, AWS SES, or Gmail) is required **IF** Password Reset functionality is desired.
    - **Plan**: For this V1 ("No notifications"), we will default to **logging emails to the console** or using a dummy configuration, unless SMTP credentials are provided.

### Secret Management
- **Method**: **External Secrets Operator**.
- **Source**: Google Cloud Secret Manager.
- **Implementation**: The Helm chart should include conditional templates for `ExternalSecret` resources or expect the secret to be pre-created/managed by ESO.
- **Specific Secrets**:
    - `POSTGRES_PASSWORD`
    - `SECRET_KEY` (Used for App Security & Building Code).
    - `SMTP_PASSWORD` (Optional, if email is enabled).

### Networking & SSL
- **Termination**: Handled by Cloudflare (Edge).
- **Cluster Traffic**: Unencrypted (HTTP) behind the Ingress/Tunnel.
- **Ingress**: configured for Traefik.

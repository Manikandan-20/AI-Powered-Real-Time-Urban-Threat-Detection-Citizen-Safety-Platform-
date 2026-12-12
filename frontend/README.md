# UrbanGuard AI — React Frontend

Frontend dashboard and citizen safety portal for the **AI-Powered Real-Time Urban Threat Detection & Citizen Safety Platform**.

> **Academic Prototype Notice:** Citizen SOS requests and emergency reports are sent solely to the application's administrator dashboard and do not directly contact police, fire, or ambulance services.

---

## Tech Stack

- **React 18** + **Vite**
- **Tailwind CSS v4**
- **React Router DOM**
- **Axios** (with JWT Bearer interceptors & upload progress)
- **Recharts** (analytics and trend visualizations)
- **React Leaflet + Leaflet** (OpenStreetMap geolocation markers)
- **Lucide React** (icons)
- **React Hot Toast** (real-time alert & action notifications)

---

## Setup & Commands (Windows CMD)

1. Navigate to the frontend directory:
   ```cmd
   cd /d E:\Urban-Threat-Detection\frontend
   ```
2. Install dependencies:
   ```cmd
   npm install
   ```
3. Configure environment variables (`.env` is pre-configured from `.env.example`):
   - `VITE_API_BASE_URL=http://127.0.0.1:8000`
   - `VITE_WS_BASE_URL=ws://127.0.0.1:8000`
4. Start the development server:
   ```cmd
   npm run dev
   ```
   Open `http://127.0.0.1:5173` (or `http://localhost:5173`).
5. Run a production build:
   ```cmd
   npm run build
   ```

---

## Implemented Pages & Roles

- **Public Auth:** `/login`, `/register` (Citizen registration)
- **ADMIN & OPERATOR:** `/dashboard`, `/cameras`, `/video`, `/incidents`, `/alerts` (live WebSocket `/ws/alerts`), `/emergencies`, `/map`, `/analytics`
- **ADMIN Only:** `/users` (user provisioning & role administration)
- **CITIZEN:** `/citizen` (SOS trigger, emergency report submission with consent-based GPS or manual address, and live status history)

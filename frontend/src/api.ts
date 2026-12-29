// Single source of truth for the backend base URL (TASK 03/04).
// Local dev/test fallback keeps http://localhost:8000; Docker/other environments
// set VITE_API_BASE_URL at build time (see .env.example and docker-compose.yml).
const rawBase = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim();

export const API = (rawBase || 'http://localhost:8000').replace(/\/+$/, '');

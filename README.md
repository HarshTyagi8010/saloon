# Glow

Glow, a beauty try-on service.

## Features

- **Gender selection**: Tailor available grooming and beauty services based on selection (`women`, `men`, `both`).
- **Service selection**: Choose from multiple styling services and options (e.g., haircut, beard styling, skin glow, lipstick shade, eyebrow shaping, makeup, tailored clothes).
- **Photo upload and camera capture**: Upload photos or capture directly from the device camera with client-side preview and strict format/size validation.
- **AI generated previews**: Generate realistic try-on previews through a multi-provider fallback pipeline with identity-preserving prompts.
- **Admin CRM**: Manage leads, customers, staff/admin users, provider availability, usage logs, and job audit history.

## Tech Stack

- **Frontend**: Next.js, TypeScript, Tailwind CSS
- **Backend**: FastAPI, Python
- **Database**: MongoDB
- **Media Storage**: Cloudinary (sample content only)

## Project Structure

```text
glow-saas/
├── backend/
│   ├── app/
│   ├── samples/
│   ├── tests/
│   ├── .env.example
│   ├── requirements.txt
│   └── seed.py
└── frontend/
    ├── app/
    ├── components/
    ├── lib/
    ├── .env.example
    └── package.json
```

## Prerequisites

- **Node.js**: 20+
- **Python**: 3.11+
- **MongoDB**: Local instance or MongoDB Atlas
- **Image Provider Accounts**: API credentials for configured image generation providers (e.g., Gemini, OpenRouter, xAI) and Cloudinary (for sample assets only)

## Setup

### Backend

```bash
cd backend
python -m venv .venv
# On Windows: .venv\Scripts\activate
# On macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Fill in your values in backend/.env
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### Frontend

```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```

## Environment Variables

| Name | Required / Optional | Where Used | Example Value |
|---|---|---|---|
| `MONGODB_URI` | Required (for persistent DB) | Backend | `mongodb://localhost:27017` |
| `MONGODB_DB` | Required | Backend | `glow` |
| `SECRET_KEY` | Required | Backend | `change-this-to-a-long-random-secret` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Optional | Backend | `60` |
| `JOB_RESULT_TTL_MINUTES` | Optional | Backend | `15` |
| `GEMINI_API_KEY` | Optional (at least one provider key needed) | Backend | `your-gemini-api-key` |
| `GEMINI_IMAGE_MODEL` | Optional | Backend | `gemini-2.5-flash-image` |
| `OPENROUTER_API_KEY` | Optional (at least one provider key needed) | Backend | `your-openrouter-api-key` |
| `OPENROUTER_IMAGE_MODEL` | Optional | Backend | `google/gemini-2.5-flash-image` |
| `OPENROUTER_BASE_URL` | Optional | Backend | `https://openrouter.ai/api/v1` |
| `IMAGE_PROVIDER_ORDER` | Optional | Backend | `gemini,openrouter` |
| `XAI_API_KEY` | Optional | Backend | `your-xai-api-key` |
| `XAI_IMAGE_MODEL` | Optional | Backend | `grok-2-image` |
| `CLOUDINARY_CLOUD_NAME` | Optional (sample seeding) | Backend | `your-cloud-name` |
| `CLOUDINARY_API_KEY` | Optional (sample seeding) | Backend | `your-cloudinary-api-key` |
| `CLOUDINARY_API_SECRET` | Optional (sample seeding) | Backend | `your-cloudinary-api-secret` |
| `CORS_ORIGINS` | Optional | Backend | `http://localhost:3000` |
| `MAX_UPLOAD_MB` | Optional | Backend | `8` |
| `RATE_LIMIT_UPLOADS_PER_MINUTE` | Optional | Backend | `10` |
| `RATE_LIMIT_GENERATIONS_PER_MINUTE` | Optional | Backend | `10` |
| `NEXT_PUBLIC_API_URL` | Optional | Frontend | `http://localhost:8000` |

## Running Tests

### Backend

```bash
cd backend && pytest -q
```

### Frontend

```bash
cd frontend && npm run build && npm run lint
```

## Privacy Note

User photos are never saved to disk, MongoDB, or Cloudinary. Uploaded images and generated preview bytes are held strictly in process memory with a short TTL (`JOB_RESULT_TTL_MINUTES`, default 15 minutes) and are deleted immediately upon first full retrieval or TTL expiration.

## Security Note

All API keys, tokens, and connection strings are read from environment variables only and are never committed to version control.

## License

MIT (TBD)

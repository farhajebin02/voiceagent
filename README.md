# Voice Agent for Hospital Doctor Booking

An Agentic AI assistant that lets patients search for doctors, check real-time slot availability, and book appointments using natural language — by voice or text. Built with **Agno**, **Groq (Llama 3.3)**, and **MySQL**.

## Features

- List doctors by specialization or experience
- Check doctor availability for any given date, broken down by open time slots
- Book an appointment for a doctor, date, and time slot, with slot-capacity checks (no overbooking beyond configured limits)
- Patient ID validation before booking
- Voice or text input, in the same conversation
- Multi-turn conversation with history

## Tech Stack

- **Agent framework:** [Agno](https://github.com/agno-agi/agno)
- **LLM:** Groq — Llama 3.3 70B
- **Database:** MySQL
- **Voice input:** Google Cloud Speech-to-Text + PyAudio
- **Config:** python-dotenv

## Project Structure

```
.
├── agent.py              # Main agent: tools, instructions, CLI loop
├── speech_to_text.py     # Voice input module
├── requirements.txt
├── .env.example
└── .gitignore
```

## Setup

1. **Clone the repo**
   ```bash
   git clone https://github.com/farhajebin02/voiceagent.git
   cd voiceagent
   ```

2. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

3. **Set up environment variables**
   ```bash
   cp .env.example .env
   ```
   Fill in your own values:
   - `GROQ_API_KEY` — from [Groq Console](https://console.groq.com/)
   - `MYSQL_HOST`, `MYSQL_USER`, `MYSQL_PASSWORD`, `MYSQL_DATABASE`
   - `GOOGLE_APPLICATION_CREDENTIALS` — path to a Google Cloud service account JSON with Speech-to-Text access (only needed for voice mode)

4. **Set up the database**
   The agent expects a MySQL schema with `account_app_user`, `doctor_doctor`, `doctor_doctorschedule`, `doctor_doctorschedule_slots`, `doctor_slot`, and `doctor_appointment` tables, populated with doctors, their schedules, and available slots.

5. **Run it**
   ```bash
   python agent.py
   ```
   Then choose voice or text input and try a query, for example:
   ```
   List pediatrics doctors
   Check availability for dr1@falcon on 2026-08-05
   Book appointment with dr1@falcon on 2026-08-05 at 10:00 AM
   ```

## Known Limitations

- Doctor lookup matches on exact username (case-insensitive); no fuzzy matching yet
- Patient ID is entered manually at booking time — no authentication/session layer yet
- No automated tests yet

## Roadmap

- [ ] Add patient authentication and link bookings to a logged-in patient
- [ ] Add a FastAPI layer for HTTP/WhatsApp access
- [ ] Add unit tests for each tool
- [ ] Fuzzy doctor name matching

## License

MIT

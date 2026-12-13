# 🌿 Study Studio

A web app where you can run synchronized Pomodoro sessions with friends, chat in real time, and organize your weekly study plan.

## Features
- **User Accounts:** Sign up, sign in, and sign out with a username and password.
- **Study Rooms (Up to 4 People):** Creating a room generates an 8-character invite code so others can join easily.
- **Synchronized Pomodoro Timer:** When the room admin starts the timer, it runs in sync for everyone in the room.
- **Live Room Chat:** Room members can send real-time messages to each other.
- **Weekly Planner:** Create tasks and schedule them across the week; your plan is saved to your account.
- **Fun Facts:** Read random quick facts during breaks.

## Setup & Run

### 1. Install dependencies
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Start the server
```powershell
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

### 3. Open in your browser
Visit **http://127.0.0.1:8000**

> **Tip (Testing with 2 accounts):** Open an **Incognito Window (`Ctrl + Shift + N`)** and visit the same URL to sign in with a second account and join your room using the invite code.

## Running Tests
```powershell
.\.venv\Scripts\pytest.exe
```

## Project Structure
```text
Study-Studio/
├── app/            # Backend server, security, database, rooms/Pomodoro, and API
├── static/         # Frontend files (index.html, styling/, client/)
├── tests/          # Automated feature and security tests
├── data/           # SQLite database file (created automatically)
└── requirements.txt
```

## Security
- Passwords are never stored in plain text; they are hashed with `bcrypt`.
- Sessions use `HttpOnly` cookies with CSRF protection, and tokens are revoked on sign-out.
- Only the room admin can control the Pomodoro timer, and all database queries are parameterized against SQL injection.

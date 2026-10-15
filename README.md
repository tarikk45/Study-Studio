# Daily – Front-end (HTML, CSS, JS)

Weekly planner, Pomodoro timer and Fun facts. This README covers only the front-end files.

## Files
```
static/index.html   Page structure: header, 3 tabs (Weekly Plan, Pomodoro, Fun Fact)
static/style.css    All styling (light/dark theme via CSS variables)
static/script.js    All behavior
```

## index.html
- Header with the user area (`#user`). It shows a "Sign in with Google" link to `/login`; `script.js` replaces it with the profile photo, name and a "Sign out" link once the user is signed in.
- Three `<section>` blocks (`#plan`, `#pomo`, `#fact`) switched by the nav buttons.
- Loads `/static/style.css` and `/static/script.js`.

## style.css
- Colors are CSS variables at the top (`--bg`, `--card`, `--ink`, `--mute`, `--line`, `--acc`, `--acc2`). Change them to re-theme the site.
- A `prefers-color-scheme: dark` block provides the dark theme automatically.
- The weekly grid scrolls horizontally on small screens; the planner stacks into one column under 820px.

## script.js
- **Weekly Plan:** create tasks (name, topic, average minutes), then use "Add to day" to pick a day and a start/end time. The end time is filled from the task's duration but can be edited. Items can be checked off or removed.
- **Pomodoro:** focus, short break and long break lengths, plus "long break every N sessions" (0 = never). Start/Pause, Reset, Skip, a progress ring, a beep at the end, and the countdown in the tab title.
- **Fun Fact:** a button that picks a random fact from the `F` array, never the same one twice in a row. Add your own facts by appending strings to `F`.
- **Saving:** data is always saved in the browser (`localStorage`, key `daily-state`). If the user is signed in, it is also sent to `/api/state` and loaded from there on the next visit.

## Using the front-end alone
Open `static/index.html` directly in a browser, or run `python -m http.server` inside `static/` and visit `http://localhost:8000`. Without the server, planner, Pomodoro and facts all work and save locally; the Google sign-in button does nothing, and the `/static/...` links in `index.html` may need to be changed to relative paths (`style.css`, `script.js`) when opening the file directly.

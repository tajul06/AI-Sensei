# AI Sensei — Frontend (`client/`)

React 19 + TypeScript + Vite frontend for AI Sensei, styled with a Japanese Stationery aesthetic.

## Key Features

- **Streaming Chat (`src/components/ChatWindow.tsx`, `src/lib/api.ts`)**:
  - Parses `__STAGE__:` custom status events (`"Searching textbook..."`, `"Refining query..."`, `"Evaluating math..."`) into a quiet monospace `.retrieval-status-line` that folds away once final text streams.
  - Normalizes display math (`$$...$$`, `\[...\]`, `\(...\)`) for `remark-math` + `rehype-katex`.
  - Splits single (`[1]`) and grouped (`[2, 4]`) citations into deduplicated clickable `.citation-badge` pills that open the PDF source excerpt.
- **Try Demo Guest Mode**:
  - Instant guest sessions with pre-indexed demo textbooks and subject-specific quick prompts (`src/lib/constants.ts`).

## Local Setup

```bash
cd client
npm install
npm run dev
```

Set `VITE_API_BASE_URL` in `client/.env` if pointing to a remote backend (defaults to `http://localhost:8000`).

## Build & Test

```bash
npm --prefix client run build   # tsc -b && vite build
npm --prefix client test -- --run
```

# Website

Layer: What people see

React and TypeScript, in [`frontend/src`](../../frontend/src). It holds no financial logic: every number comes from the
[API](api.md) with its [working](working.md) attached.

| Part | What it does |
| --- | --- |
| [`pages/`](../../frontend/src/pages) | One file for each page or small group of pages |
| [`book.tsx`](../../frontend/src/book.tsx) | Which portfolio is open, the sample or your own |
| [`working.tsx`](../../frontend/src/working.tsx) | Opens a number into the steps that made it |
| [`chart.tsx`](../../frontend/src/chart.tsx), [`curve.tsx`](../../frontend/src/curve.tsx) | The charts, drawn as SVG with no chart library |
| [`api.ts`](../../frontend/src/api.ts) | The one place that calls the server |

**Served by:** the same [container](container.md) as the API.

**How it fails:** an answer the server refuses is shown as its own sentence, with a way to log in or try again.

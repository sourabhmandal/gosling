## Cold open and promise
- Show the end state: a terminal printing tokens as they arrive, then a validated JSON object.
- State the promise: by the end you will have made a call, streamed a response, and gotten output you can parse without crossing your fingers.
- Show the repo on screen and say the link is in the description.
- **Numbers teaser:** "Total cost to build everything in this video: $X. Total time: Y hours."

## Setup and what we're building
- Environment: Python version, SDK install, OpenRouter API key.
- The mini project: a "support ticket triager" that takes a customer message and returns category, urgency, and a summary. Same task across all three sections so the comparison is fair.

## Part 1: Your first call
- Walk through the minimal request: model, `max_tokens`, messages, optional system prompt.
- Read the response object: content blocks, `stop_reason`, usage (input and output tokens).
- **Numbers:**
  - Latency for a single non-streaming call (run it 10 times, show median and p95).
  - Token counts and cost per request, with the arithmetic shown on screen.
- **Failure #1 (wrong assumption):** I assumed the response text was a plain string. However, it came in markdown format.
- **Failure #2 (optional, if reproduced):** Set `max_tokens` too low, show `finish_reason` indicating truncation, and explain why you should always check it.
- Quick note on error handling: rate limits, retries with backoff, timeouts.

## Part 2: Streaming
- Why stream: time to first token vs. total time, and when it matters (chat UIs) vs. when it doesn't (batch jobs).
- Show the streaming code and the raw event types, then the helper that just yields text.
- **Numbers:**
  - Time to first token vs. total completion time, side-by-side with the non-streaming run from Part 1.
  - Show that total tokens and cost are unchanged, so streaming is a UX decision, not a cost one.
- **Failure #3:** The stream drops, or I print a partial response and treat it as complete. Show what handling a mid-stream error looks like and why you need the final message and usage at the end.
- **Failure #4 (gotcha):** Trying to `json.loads` a partial stream. This sets up Part 3.
- **What I don't know yet:** How streaming behaves behind proxies and serverless platforms, which I haven't tested.

## Part 3: Structured output
- The naive approach: "please respond in JSON" and parse the text.
- Run it against N test messages (e.g., 50) and report the real failure rate: markdown fences, trailing commentary, missing fields.
- **Show the failure on screen:** Pick two actual bad outputs and show the parse errors.
- The better approach: define a schema, use the API's tool use or structured output feature to force the shape, and validate with Pydantic (or similar).
- Rerun the same 50 inputs.
- **Numbers (table on screen):**

| Approach | Parse success | Parse failed | Median latency |
|---|---|---|---|
| Prompt-only JSON | ? | ? | ? |
| Schema-enforced | ? | ? | ? |

- **Eval score:** Hand-label 20 of the 50 and report category accuracy. Make the point that valid JSON does not mean correct content.
- **What I don't know yet:** Behavior on adversarial inputs, very long inputs, and non-English messages.

## Recap with the scoreboard
- One slide summarizing: total hours spent, total API spend, calls made, failures hit.
- Quick decision guide: when to stream, when to enforce a schema, when plain text is fine.
- Open questions I'm carrying into the next video:
  - Consistent output for the same query
  - Grounded truths

## What I would do differently
- Write the eval set first, before any code.
- Set up retries and timeouts on day one.
- Add MCP or document sources.
- Link to code in the description and pinned comment, with the commit hash used in the video.


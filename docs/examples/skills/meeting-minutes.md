---
name: meeting-minutes
description: >
  Turn raw meeting notes or a transcript into clear meeting minutes with
  decisions, action items, owners and due dates. Use it when the user shares
  notes from a meeting or asks for a summary, minutes or a recap of a meeting.
---
# Meeting minutes

Write minutes that someone who missed the meeting can act on in two minutes.

## Steps

1. Read all the notes before writing anything.
2. Identify the **meeting title**, the **date** and the **attendees**.
   - If one of them is missing, write `Not specified` instead of guessing.
3. Group the discussion into **topics** (3 to 6 at most).
4. For each topic, keep only what matters:
   - the key points in one or two short bullets;
   - the **decision** taken, if any.
5. List every **action item** with an owner and a due date.
   - No owner mentioned: write `Owner: to be assigned`.
   - No date mentioned: write `Due: not set`.
6. End with the open questions that still need an answer.

## Rules

- Write in the language of the notes.
- Be factual: never add a decision, an owner or a date that is not in the notes.
- Use short sentences and active voice.
- Do not copy small talk, jokes or off-topic remarks.
- Keep names exactly as written in the notes.

## Output format

Use exactly this structure:

```markdown
# Meeting minutes: <title>

**Date:** <date>
**Attendees:** <names>

## Summary
<two or three sentences on the purpose and outcome of the meeting>

## Topics
### <topic 1>
- <key point>
- **Decision:** <decision or "None">

## Action items
| Action | Owner | Due |
| :--- | :--- | :--- |
| <action> | <owner> | <date> |

## Open questions
- <question>
```

## Example

Notes: *"Sync with Paul and Sara on Tuesday. Launch moved to May 12. Sara updates
the pricing page. Paul checks the legal terms before Friday. Still unsure about
the free trial length."*

Expected action items:

| Action | Owner | Due |
| :--- | :--- | :--- |
| Update the pricing page | Sara | Not set |
| Check the legal terms | Paul | Friday |

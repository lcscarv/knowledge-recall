---
name: notes-page
description: Build a browsable page of the user's whole knowledge base (the recall server) and open, publish or update it. Use when the user wants to see, browse, read, share or open their notes as a page, or asks for their notes page or its link. Not for a single topic recalled in chat.
---

# notes-page

Turns the knowledge base into one self-contained HTML page: a topic list, each
topic's key points, collapsible sections with sources and a "recheck" badge on
stale ones, the project checklist, and search across everything.

## Steps

1. **Build it.** Call `build_notes_page` with `language` set to the language the
   notes are written in (`pt` for Portuguese, otherwise `en`): the page opens with
   labels in that language, and a button on the page switches them. It writes
   `<knowledge base>/.viewer/notes.html` and returns `path`, `topics` and
   `artifact_url`. With zero topics, say the base is empty and offer to start
   it with the `remember` skill instead of publishing an empty page.

2. **Put it where the user reads it.**
   - **`artifact_url` returned and an artifact publishing tool available:**
     republish the file at `path` to that same artifact, as a new version.
     Read the artifact's current state first (version, who it is shared with)
     and keep its title. If the tool refuses to attach a file outside the working
     folder, copy `notes.html` to your scratch or temp folder and attach the copy. Tell the user the page was updated, not published:
     sharing does not change.
   - **No `artifact_url`, publishing tool available:** offer to publish it as a
     private artifact. After publishing, call `build_notes_page` again with the
     new `artifact_url`, so later saves update the same page.
   - **No publishing tool:** give the `path` and offer to open it in the
     browser (`open` on macOS, `xdg-open` on Linux).

3. **Link to a topic** when it helps: anchors are `#<topic>` and
   `#<topic>--<NN>` for a section, e.g. `<url>#docker--02`.

The page is self-contained: the notes and its markdown renderer are embedded in the
file, so it renders offline. Only the fonts come from Google Fonts, with system fonts
as the fallback.

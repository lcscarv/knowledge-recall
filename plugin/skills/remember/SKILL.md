---
name: remember
description: Save what the user learned into their personal knowledge base (the recall server), organized by topic, so it can be recalled, applied and quizzed later. Use when the user asks to save, remember, note down, record or "not lose" concepts, explanations or summaries they studied, or to start their knowledge base. Not for preferences or facts about the user, and not for a project's own documentation.
---

# remember

Turns what was studied in a conversation into durable entries of the user's
knowledge base. All writing goes through the recall server's tools; never edit
the knowledge base files directly, because the tools keep the index, section
numbers and dates consistent.

Before anything else, read `FORMAT.md` in this skill's folder: it defines the
structure, what goes in and what stays out.

## Steps

1. **See what exists.** Call `list_topics` and `list_tags`. An empty topic list
   means a new base: say so, and that this will be its first topic.

   If `list_tags` returns `"source": "default"`, the user has never set up their
   tags. Before the proposal, show the starting list (each tag with its
   description, compactly) and ask whether to keep it as is or add tags that fit
   what they study, or remove ones they will not use (`remove_tag`, after the
   first topic is saved). Ask this once; after the first save the source is `"base"`.

2. **Gather the material.** Re-read the conversation (and any files the user
   pointed to) and list the concepts, decisions with their reasons, checklists,
   pitfalls and comparisons worth keeping. If the user gave a focus ("only the
   part about X"), keep to it.

3. **Filter.** A cluttered base stops being used, so be selective:
   - keep what they will want to recall months from now;
   - drop what only mattered in this conversation;
   - drop or generalize project-specific names, and never save secrets;
   - do not invent: leave out anything that stayed uncertain, or mark it as uncertain.

4. **Fit into topics.** Prefer extending an existing topic to creating a near
   duplicate. For an existing topic, read its summary (`get_summary`) and the
   sections you would touch (`get_section`) so nothing is duplicated.

5. **Show the proposal and wait for approval.** Per topic:
   - new topic: its slug, one-line description and 1 to 3 tags from `list_tags`;
   - an existing topic you extend that has no tags yet: the tags you suggest for it;
   - a new tag, only when no existing one fits: its slug and description, marked
     as new. Prefer an existing tag that is close enough;
   - each new section: title and full content;
   - the new `summary.md` and any `apply.md` additions, in full.
   Then list what you left out and why, one line each. Write nothing before the
   user approves; they may cut or change items.

6. **Write**, in this order:
   - `add_tag` for each approved new tag;
   - `create_topic` for each new topic, with its approved tags;
   - `set_topic_tags` for each existing topic whose tags were approved;
   - `save_section` for each approved section (it returns the section number);
   - `write_topic_file` with `summary`, so its section list matches the
     numbers just returned and its key points include what changed;
   - `write_topic_file` with `apply` when there are new verifiable items.

7. **Refresh the notes page** if the user has one: call `build_notes_page`, and
   if it returns an `artifact_url`, follow the `notes-page` skill to republish
   it there. A page that lags behind the notes stops being trusted.

8. **Confirm** with the topics and section numbers written, and how to use them:
   ask "what did I learn about <topic>?" or run the `quiz_me` prompt.

## Correcting notes

When the user asks to remove a section, retitle it, rename a topic, change its tags,
or remove, merge or rename a tag:

1. Show exactly what changes: the section or topic, its current and new name, and
   the summary.md lines that will be updated. Wait for approval.
2. Use `delete_section`, `rename_section`, `rename_topic` or `set_topic_tags`;
   for tags, `remove_tag` (with `replace_with` to move the topics that use it:
   merging is removing into another tag, renaming is `add_tag` then `remove_tag`
   into the new name). Never move or delete files directly. Section numbers are never shifted: a deleted number stays unused.
3. Update the section list in `summary.md` with `write_topic_file` (not needed
   for a change of tags). For a tag in use, step 1 lists the topics that move.
4. For `rename_topic`, tell the user that links to the old name stop working and that
   checklist marks on the notes page reset.

## When there is nothing durable

Say so and write nothing. A small, reliable base is worth more than a big one.

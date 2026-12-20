# Knowledge base format

The recall server stores notes as markdown files. File names, section numbers,
the index table and dates are handled by its tools; this file is about what to
write and how.

## Layout

```
<knowledge base folder>/
  index.md                    one row per topic (written by create_topic and save_section)
  tags.md                     the tags topics can have (created on the first save with tags)
  <topic>/                    lowercase slug: terraform, aws-networking
    summary.md                the essentials in 10 to 25 lines
    apply.md                  checklist for applying the topic to a project
    sections/
      01-<slug>.md            one idea per section, in depth
```

Why split it: recalling reads only `summary.md`; going deeper reads only the
sections needed. The base can grow without every lookup loading all of it.

## summary.md

```
# <Topic>

<one sentence: what it is and what it is for>

## Key points
- 5 to 12 bullets, each an idea worth remembering on its own

## Sections
- 01 Short title: one line on what is there
```

Keep the section list in sync with the sections that exist: after every
`save_section`, rewrite the summary with `write_topic_file`.

## sections/NN-slug.md

`save_section` writes the `# Title` heading; send only the body:

```
Verified on: YYYY-MM-DD
Sources: conversation (YYYY-MM-DD); <official URL>

<concept, why it matters, a short example, pitfalls>
```

- One section, one idea. Past roughly 120 lines, split it.
- Code examples only when they teach something the text does not.
- "Verified on" is the date the content was checked against its source. It is
  what tells you when a cloud or framework topic has aged.

## apply.md

```
# Apply <topic> to a project

## When it applies
- signs in a project (files, dependencies, folders)

## Checklist
- [ ] item you can verify in the code, with the reason in half a line

## Common pitfalls
- pitfall: how to detect it
```

## What goes in and what stays out

In: durable, reusable knowledge: concepts, decisions with the reason,
checklists, pitfalls, comparisons.

Out:
- names of clients, colleagues, repositories, buckets or internal URLs;
- secrets, credentials and personal data;
- details of one specific project (generalize: "a sales agent", "a document bucket");
- things that only mattered in that conversation: command output, trial and error.

## Tags

Each topic has 1 to 3 tags: the broad areas it belongs to, so the user can ask
"what did I study about AWS?" and the notes page can filter. A topic that spans
two areas gets both (a RAG topic on AWS: `rag`, `aws`).

- Tags come from the base's `tags.md`, one per line as `- slug: description`;
  `list_tags` reads it. The server refuses any other tag.
- A tag names an area, not the topic itself: a Terraform topic is `iac`, not
  `terraform`. Add a new tag only when several topics could share it.
- `add_tag` and `remove_tag` change the list; removing a tag in use moves its
  topics to another tag, so no topic is left without one.
- Tags are lowercase English slugs whatever language the notes are in: they are
  identifiers, like topic slugs.

## Sources

Content from the web goes in with its URL under "Sources", and only after the
user approves it. Prefer official documentation for frameworks and clouds.

## Language

Write in the language the user studies in, headings included: the templates
above are in English only as examples, so translate "Key points", "Sections",
"Verified on", "Checklist" and the rest. Keep one language per base: if topics
already exist, follow theirs. Keep technical terms in their original form when
that is their real name.

# Security policy

## Supported versions

Only the latest release of the plugin gets fixes, so please check that the
issue still happens on it before reporting.

## Reporting a vulnerability

Please do not open a public issue. Report it privately through the
**Report a vulnerability** button in this repository's Security tab.

Include the plugin version, what you did, and what happened. A short
reproduction, such as a tool call with its arguments, helps the most.

This is a personal project maintained in spare time: reports are read and
fixed on a best-effort basis, without a guaranteed response time.

## What counts

The server reads and writes markdown files on the user's machine and builds an
HTML page from them. These are security issues:

- a tool call that reads or writes outside the knowledge base folder
  (`KB_DIR`, by default `~/.claude/knowledge`), for example through a topic,
  section or tag name;
- a note whose content runs script in the notes page;
- a write that succeeds while the server runs with `KB_READ_ONLY=1`.

Not security issues: what the model chooses to save after the user approved
it, and the content of notes the user wrote themselves.

# Bundled libraries

`viewer.py` inlines these files into the notes page, so the page renders offline and loads
no code from a CDN. They are copied unchanged from the official npm packages.

| File | Package | License |
|---|---|---|
| `marked.min.js` | marked 12.0.2 (`marked.min.js`) | MIT (`marked.LICENSE.md`) |
| `purify.min.js` | dompurify 3.5.2 (`dist/purify.min.js`) | Apache-2.0 or MPL-2.0 (`purify.LICENSE`, `purify.LICENSE-MPL`) |

npm package integrity (as published in the registry):

- marked 12.0.2: `sha512-qXUm7e/YKFoqFPYPa3Ukg9xlI5cyAtGmyEIzMfW//m6kXwCy2Ps9DYf5ioijFKQ8qyuscrHoY04iJGctu2Kg0Q==`
- dompurify 3.5.2: `sha512-RvrJuC66vrhoj+qX7KJCM8b4831WYkav0NakRZhnAT283CIBYTfl87wAkqO6r9OPKJDoaNcMexNQRIDW94azOg==`

## Updating

1. Check the security advisories of both projects on GitHub before choosing a version.
2. `npm pack marked@<version> dompurify@<version>` in an empty folder; npm checks each
   tarball against the registry's integrity hash. Compare it with `npm view <pkg>@<version> dist.integrity`.
3. Copy the files and licenses listed above, update this table and the expected versions in
   `tests/test_page.py`, then open the page and check that notes still render.

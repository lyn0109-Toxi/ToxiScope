# Developer sidebar and feedback email drafts

Date: 2026-12-14 (America/Chicago).

The sidebar adds a public developer card and a collapsible feedback section
below the existing navigation, project settings and reading guide. The owner
explicitly supplied the exact name `Young Lee`, role/affiliation
`Founder in ToxiGuard-Platform Noea` and email `lyn0109@gmail.com`. These strings
are preserved in either UI language. The repository link is separate.

Feedback contains only the chosen category, optional title and message. It is
an email draft, not an application-side delivery service. No SMTP/API request,
feedback database or disk persistence was introduced. Project identity,
compound/SMILES, dose, source documents and analysis exports are not attached.
The user must open and send the draft in an email client. The UI never claims
sent or received status. No actual email was sent during verification.

The builder retains original message text, including supported line breaks,
Unicode and punctuation, and URL-encodes subject/body separately. It rejects
control characters in the title and unsupported message controls. Bounds are
120 title characters and 4,000 message characters. The app uses a conservative
6,000-character mail-link bound, rather than claiming a universal email-client
limit. Longer drafts retain their complete subject/body for preview and TXT
download, with a blank email link. Inputs are never silently truncated.

Draft fingerprints cover only the exact feedback fields. Changed fields hide
the old prepared link until preparation is requested again. Locale, workspace
and view changes retain canonical feedback inputs and the original raw draft.
Native select labels capture the rendering locale, avoiding delayed evaluation
against another session/language. Existing project and scientific state remain
separate from feedback state.

The focused suite passed **19 selected tests**, covering the profile, escaping,
recipient/query encoding, header injection, bounds, long-message preservation,
stale links, two-language categories, sidebar placement, and scientific/export
state preservation. Independent read-only review and compilation passed.
Results and source hashes are in `sidebar-support-validation-summary.json`.

An initial full-app test timed out while macOS tried to read cloud-only PNG
placeholders. The final test uses a test-only guard that rejects only actual
`SF_DATALESS` files under `assets/*.png`, exercising the existing missing-image
fallback. Readable images, feedback, source data and analysis code are not
patched. Production asset loading was not changed. The local browser later
rendered the real application, developer card, prepared recipient/body and
stale-link behavior; Korean/English switching retained the entered text.

These checks establish UI/draft behavior, not email-client configuration or
successful mail delivery. The existing anyio pytest-plugin deprecation warning
remains; the historical full test suite and a formal accessibility audit were
not run for this isolated sidebar change.

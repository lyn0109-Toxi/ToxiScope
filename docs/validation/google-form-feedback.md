# Google Form feedback

Date: 2026-12-15 (America/Chicago).

The feedback form was created and published using the owner's Google account,
`lyn0109@gmail.com`. The sidebar's primary feedback button opens this fixed
[respondent URL](https://docs.google.com/forms/d/e/1FAIpQLSfAIztzvKVoiubNSWG3VNV7MFKXWZbzfRjXBQ_txq0bUQjtdw/viewform).
It contains no prefilled app, project, analysis or email data. Respondents write
their feedback in Google Forms and explicitly submit it there.

The form contains five questions:

| Question | Input | Required |
| --- | --- | --- |
| Feedback type | Bug, feature, data/source correction, usability/design, other | Yes |
| App area | Six screen groups, including excipient review | No |
| Subject | Short text | No |
| Details | Paragraph; reproduction steps, expected behavior or correction evidence | Yes |
| Reply email | Short text with email format validation | No |

Automatic email collection and one-response/sign-in restriction are off.
There is no file upload. Response summaries are not exposed to respondents.
New-response email notifications were enabled for the owning account. The
editor's **Responses** tab is the owner-facing inbox:
[open form editor](https://docs.google.com/forms/d/1kOU4_WNo9OKUJRB572zqtsIZFVl6DuFXs7KIp2iH1J8/edit#responses).
The editor URL does not confer editing access.

The browser confirmed publication, the five questions and their required/optional
states. A separate Chrome Incognito window loaded the form without signing in,
with editable fields and the submit button available. Entering `invalid-email`
and leaving the optional email field displayed the configured format error.
That temporary window was closed without submitting. No synthetic feedback was
added, so actual response delivery and notification receipt were not exercised.

The existing email draft alternative remains below a divider. Its input bounds,
encoding, stale-draft checks, TXT download and session behavior are unchanged.
The earlier email-only validation is retained as a historical record in
`sidebar-support.md`; it does not describe the new primary feedback destination.

Focused automated results and deployment verification are recorded in
`google-form-feedback-validation-summary.json`. This is a UI/link validation,
not a full historical-suite run or an accessibility certification.

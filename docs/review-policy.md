# Pull request review policy

Mergeguez is the required named reviewer. The active review declaration is
`.speculoos/review-evidence.json`, and the review route is the existing host broker.
Local independent reports remain useful advisory evidence; they cannot satisfy
the required named-review gate.

Before requesting a review, verify the repository review allowlist, authorized
actor and configured production GPT-5.6 route. Keep that route unchanged until
its release is explicitly approved. A missing capability is a blocker; do not
change credentials, permissions, provider routing or shared broker policy to
work around it.

Review evidence must bind the repository, PR number, base branch and SHA, head
branch and SHA, and every changed file with a complete patch. The reviewed head
must still match the live PR head. Missing, stale, skipped, refused, incomplete
or advisory evidence cannot approve the change. Unresolved blocking findings
prevent merge. Read published evidence back through the approved adapter.

The request path is Speculoos `request-review --reviewer mergeguez` through the
approved broker. Its native-review author guard remains enabled: Mergeguez cannot
submit native approval on a PR authored by `mergeguez[bot]`. Keep review blocked
until the shared reviewer owner confirms an eligible supported evidence route;
do not reinterpret a comment or local advisory report as approval.

The scoped successor branch `feat/cursorbench-evidence-human-review` keeps
App-authenticated pushes and creates its PR through the existing explicit
`create-pr --as-user --expected-user-login fr-meyer` broker lane. Verify the
created PR author as `fr-meyer`. Preserve PR61 and its branch, and bind the
actual successor PR number in the manifest, task, GitHub surface and
post-merge contract before review. Unbound identity keeps review and merge
blocked; it does not authorize native self-approval or an advisory fallback.

After any code, configuration or documentation change, publish the complete
candidate and verify fresh Python 3.10 and Python 3.12 CI plus named review for
that exact head. Validate task identity, the post-merge contract and actor policy
before requesting review. The merge actor remains `user_api`; automatic merge
and branch deletion remain disabled. Merge and post-merge readback use the
guarded Speculoos route.

Completed tasks, prior review reports and historical surface notes describe
earlier configurations. They do not enable another active reviewer or a fallback.

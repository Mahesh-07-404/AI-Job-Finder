# M41 Draft management · low level design

Career artifacts hold the original generated draft. A separate owner-scoped table stores immutable later snapshots. Updates acquire the profile row lock before checking the revision.

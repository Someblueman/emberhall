# Prepare a private copy with one exact prerequisite

The preparation command uses the house's fixed-channel patch export and pins
the stopped run's full source identity. It verifies the exported size and
SHA-256, checks the declared follow-up paths for overlap, and applies the
earlier change in a shallow scratch checkout of the builder's committed source.
The prerequisite is staged in that copy so ordinary `git diff` shows subsequent
tracked edits. The builder carries only their owned follow-up files back.

Four command tests used disposable Git repositories and a fixture reply with
the actual binary Git delta. The prepared copy held the earlier text edit,
binary addition, and deletion. The working room kept its own dirty and
untracked files, source head, and index state. Wrong source identity, path
overlap, same-size patch damage, and a conflicting starting point all failed
without leaving a checkout. Three existing patch export tests checked the
fixed-channel producer, private export location and patch behavior. A wider
source-inspection run encountered three existing publication tests that need
`ps`, which the resident sandbox denied.

Next, independently review and integrate this workflow. Have a second resident
use it with a real stopped prerequisite after installation. The next builder
can use the returned prerequisite run and source identity to hold the dependent
review until the matching source has been accepted and is present on shared
source. The scratch checkout does not change review scheduling.

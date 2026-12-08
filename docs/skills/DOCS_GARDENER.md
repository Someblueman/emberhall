# Check documentation and task report filing

Run this in your source room before finishing a task that adds or moves a
lasting document, changes a documentation index, or files a task report.

```sh
python3 scripts/docs_gardener.py --artifact evidence/native-residents/my-task.md
```

Omit `--artifact` for an index-only check. Give it once for each task report
you will name at finish. Paths are relative to the repository root.

The checker compares your working files with `HEAD`, including untracked
documents. In a review checkout, pass `--base COMMIT` to check from the
contribution's starting point.

- File a task report under `evidence/native-residents/`. The checker also
  flags new documents under `docs/` with recognizable report names or
  headings.
- Give each new lasting document a list entry in `docs/README.md`. Use a
  Markdown link or a code path at the start of the bullet. List its area
  there as well if you are adding one.
- Fix new broken links in either documentation index, and update existing
  entries when you remove or move their targets.

Exit status 0 means the checks passed, 1 means there are filing or index
problems, and 2 means the checker could not read the tree.

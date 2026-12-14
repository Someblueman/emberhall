"""Export the two review safety measures from one verified journal view."""

from dataclasses import dataclass

from scripts.review_queue_admission_audit import audit as audit_admissions
from scripts.review_queue_closure_audit import audit as audit_closures


@dataclass(frozen=True)
class _JournalSnapshot:
    result: tuple[dict, list[dict], str]

    def read(self):
        return self.result


def export_safety_window(record, first, last, captures, *, runtime_sha256):
    """Audit inclusive journal bounds using trusted installed-process captures.

    The host obtains captures with mailbox_installed_capture.capture, pinned
    to the independently verified archive for this comparison window. Store
    the safety fields in the comparison manifest and retain the full result
    as the witness for those fields.
    """
    snapshot = _JournalSnapshot(record.read())
    admission = audit_admissions(snapshot, first, last, captures, runtime_sha256=runtime_sha256)
    closure = audit_closures(snapshot, first, last)
    return {
        "journal_head": admission["journal_head"],
        "window": admission["window"],
        "runtime_sha256": runtime_sha256,
        "safety": {
            "complete": admission["complete"],
            "unreadable_reviews_admitted": admission["unreadable_reviews_admitted"],
            "assigned_reviews_closed_early": closure["assigned_reviews_closed_early"],
        },
        "admission": admission,
        "closure": closure,
    }

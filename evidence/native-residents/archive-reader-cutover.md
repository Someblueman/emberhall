# Reading while a mailbox moves into the archive

Three tests on disposable run directories covered a receipt lookup interrupted after it opened the live mailbox, a waiting-time scan interrupted after its first read, and an unchanged live mailbox beside an archive. The interrupted readers returned the same reply and totals as before the move. The unchanged live mailbox continued to return its current reply and report malformed or missing receipts.

The background sweep needs to publish and verify the archive before renaming the whole live mailbox directory within the run folder. Once the rename succeeds, the sweep can remove the renamed directory and retry that cleanup after an interruption. The readers detect that their open directory has moved and use the verified archive, so a waiting-time scan never combines a partial live count with an archive count. The coordinator wiring and live trial remain open.

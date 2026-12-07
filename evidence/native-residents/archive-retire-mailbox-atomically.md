# Retire a verified mailbox before removing its files

The independent interruption trial at sequence 103237 found that the archive was sound, but a reader could still open the live mailbox after its first receipt was deleted. The sweep now renames the verified mailbox within the run directory before it unlinks anything inside it. On the next pass it verifies any remaining retired files against their original names in the archive before resuming cleanup.

On a disposable run, an interruption after the first receipt unlink left one file in the retired directory. Both receipts and waiting totals matched while cleanup was interrupted and after the next pass removed the remaining file. Separate cases kept the remaining bytes when the archive was missing, corrupt, or lacked the exact receipt bytes. The focused suite ran 68 tests with one skip, and all 16 reader and retention tests passed together on a disposable copy with the reader cutover applied.

Integrate with the reader cutover before installing the background sweep. Repeat the independent interruption trial and witness an installed sweep answering requests before closing the milestone.

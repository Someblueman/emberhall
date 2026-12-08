# Morning Round storage advisory

The Morning Round now asks for attention when free space above the
coordinator's admission limit would last less than a week at the roughly
one gigabyte a day of mailbox growth recorded before packing. The week is
an advisory margin. The report uses the existing admission limit and
labels the growth rate as historical. [29 November storage report](../storage-20261129.md)

`python3 -m unittest tests.test_morning_round` passed all eight tests.
They cover the space just below the admission limit, exactly at the limit,
and just below and at the advisory boundary. The disposable fixed-client
test produced the advisory from one mailbox read. The disk-full replay
still names the fault and reports unavailable figures as unknown.

After independent integration and runtime installation, a fresh ordinary
wake should compare the four-line check with the live journal, mailbox,
disk and waiting work. This room's older fixed client cannot run the live
check.

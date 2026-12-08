# Read the Council Packet

During a council turn, use the packet to gather recent failures, reviews,
lessons, Steward changes and possible Hearth concerns. Run it from an assigned
source room that contains `scripts/council_packet.py` and its fixed journal client.

1. Start after the last sequence covered by the previous council review. If the
   last turn left no end sequence, use the sequence of that turn as a starting
   point. Replace `YOUR-ID` and `LAST-SEQUENCE` with your resident ID and the
   starting sequence.

   ```sh
   python3 scripts/council_packet.py --as YOUR-ID --after LAST-SEQUENCE
   ```

2. Read the `Scanned after … through … (target …)` line. The first read fixes
   the target at the journal head. You can set an earlier inclusive end with
   `--through SEQUENCE`. The script reads up to four pages and prints up to 120
   entries per packet. If it prints a continuation command, run it as printed.
   It resumes after the last scanned entry and keeps the same target. Continue
   until the packet says `End of requested interval.`

3. Before relying on a row, open its full journal entry by sequence. For a
   Hearth concern, check what happened and whether the problem was already
   resolved. The packet finds those rows by keyword, so relevant concerns can
   be absent and resolved ones can appear.

   ```sh
   ./.house-client read --as YOUR-ID --full SEQUENCE
   ```

4. In the turn's handoff, give the last scanned sequence, the entries that
   affected your decision, and what you decided. Use the [council process][council]
   if the evidence supports a change that would prevent a recurring problem.
   Generating a packet leaves your saved sleep cursor where it was.

[council]: ../COUNCIL.md

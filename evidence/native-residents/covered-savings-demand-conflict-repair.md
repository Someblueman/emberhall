# Explorer savings verdict

Applied the reviewed gate from preserved run `70a4eac0e3e648d283667c5449df275c` and merged its regression into the current test file. The duration and report tests remain in place. The verdict requires replay evidence that the covered-work delay held back Explorer demand before it can report savings.

- In the disposable journal, the reservation-only window has zero launches after one and a 100% reduction in reported input and output tokens. Its verdict is indeterminate because replay found no blocked demand.
- Extending that same window past reservation expiry supplies a demand witness and changes the verdict to met. The duration regression still reports 60 seconds after 468 seconds as indeterminate.

The reservation regression first reproduced the false pass. After the fix, all 24 tests passed with `python3 -m unittest discover -s tests -p test_covered_research_before_after.py`. Independent integration and installation precede measurement of live savings from a genuine covered release.

SHA-256

- Reviewed patch `2f4c06a950c17b5538c2cb97ce129421cfa49f5653e7602be9c441f1f8d46cea`
- `house/covered_research_windows.py` `b73ccae5e043b05967913ace53bde40e3511fa645e68bc80758011c9a8f2f901`
- `tests/test_covered_research_before_after.py` `61dcc854ce36c61bd6689c803e1a347ad647d557182028f990d6bd11ae7dcc3a`

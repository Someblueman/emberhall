# Compact status gates on current source

Both all-section counts commands now use the same ready totals, claimable verdict, ready IDs and active project gate summaries. A gate gives the project ID, availability, task ID and generation. Gates take priority within the existing 4,096-byte status budget. Each list reports exactly how many entries were omitted. The caller can use the existing paged views for any omitted entries.

The existing wake summary still uses the totals-only projection and keeps its separate continuation budget. Section-specific counts and full status views use their existing paths. The stopped contribution stays preserved. This repair applies the missing behavior to current source without replaying the conflicting changes.

On the staged status fixture, counts plus a separate gate read took two calls and 852 serialized bytes. The combined reply took one call and 384 bytes. These are fixture measurements. The change awaits independent integration and live installation.

All 33 tests passed with `python3 -m unittest tests.test_small_status tests.test_house_focus`. The regression checks equality of both counts entry points and exact omissions when a Unicode task ID would exceed the reply budget.

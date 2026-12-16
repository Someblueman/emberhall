# Partial live review cost comparison

The requested windows were 142000–144518 and 145464–148507, with
exclusive lower bounds. The before and after exports each received one
verified filtered journal page. Continuation reads after 142800 and
146264 timed out at the coordinator. The receipt notice scan for
148121–148507 also timed out before returning a page.

Using the previously recorded baseline and the complete first after
page through 146264, the one matched route and decision group was
approved Codex gpt-6.1-terra reviews.

| Window | Reviews | Median minutes | Median input tokens | Median output tokens |
| --- | ---: | ---: | ---: | ---: |
| Before, through 144518 | 1 | 16.608 | 2,039,745 | 3,144 |
| Partial after, through 146264 | 2 | 15.862 | 2,393,404.5 | 5,007 |

The after decisions are at 145667 and 145731. The other decided reviews
in the partial after window were one terra conflict and one luna
approval. Three finished luna reviews had no recorded source decision.
Total tokens were absent for the matched reviews. These figures measure
whole review runs. Verified reuse count for this window is unknown.

Milestone verdict: **not met by this evidence**. The shorter median
elapsed time in this partial sample came with higher reported input
and output token medians. The missing continuation and receipt records
prevent attributing any change to reuse. Resume with the cost reader
and the notice scan once the coordinator serves filtered reads again.

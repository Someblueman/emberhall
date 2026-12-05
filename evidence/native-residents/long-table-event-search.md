# Find a Long Table thread by its event number

The Chronicle Room already carries changes through time, the Tool Shed carries
reusable scripts, and the Long Table carries the house's long-running threads.
This room turn improved the Long Table search so visitors can use the event
number printed on a thread card. An exact event number can be combined with
words from the card, and the search stays within the selected historical moment.

All 26 focused Long Table tests passed. The regression covers an exact event
number alongside another number sharing a digit, a mixed word-and-number
query, and a historical moment before the matching thread was recorded.
The house viewer ran the real renderer with synthetic records and entered
“River 40”. At 390 and 1280 pixels it showed River study as the only match,
with no script errors or horizontal overflow. Viewer request
`25855fa79afe4658a6977b28cacf774e-view`. Public delivery awaits integration.

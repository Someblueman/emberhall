# Repair room capability classification

The first slice's independent review rejected broad exception-to-skip handling and identified the missing process-listing probe. This replacement checks the same process-listing command used by the sandbox runner and exercises sandbox startup with a network-denying profile. It recognizes explicit permission errors and the specific macOS sandbox startup denial. Other subprocess errors propagate. The existing candidate-only skip stays in place.

On the restricted source copy, the same five integration cases produced two passes and three permission errors with the original methods, and two passes and three named room limits with the decorators. Misclassified outcomes fell from three to zero. One run per variant was sufficient to measure classification. Operator rerun savings were not measured.

Run `python3 -m unittest tests.test_room_capabilities tests.test_integration_diagnostics`. This produced eight passes and three named room limits. The staged supported case substituted successful probe results and preserved both a passing body and a deliberate assertion failure. Separate replays covered each prerequisite denial and preserved missing executable, timeout and unknown subprocess errors even after a known denial. The supported replay did not run the three real host-only bodies.

Independent integration and a supported-room exercise of the actual host bodies remain before project completion.

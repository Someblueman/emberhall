# Explain verification receipt fallback

The independent milestone decision at 169607 found that both receipt decisions fell back to full checks. Previously, any exception was reported as a launch failure, even if the runner had started and then timed out or failed during cleanup.

The existing integration report now distinguishes a timeout, permission error, missing file or other runner error. Each still requires full checks, and the report uses fixed text so it carries no raw command arguments, paths or exception messages.

All 22 receipt unit tests passed. The new reviewer decision test exercises all four errors and checks both the fallback and its reason. This change awaits independent integration. The actual failure in the earlier trial remains unclassified. After installation, use the new reason if the next receipt falls back and count savings only from successful reuse with a matched full review.

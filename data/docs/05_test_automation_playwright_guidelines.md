# Test Automation Guidelines: Playwright

## Purpose
Consistent Playwright patterns keep NorthStar Rev's end-to-end UI suite fast,
maintainable, and trustworthy across customer implementations. Flaky UI tests erode
release confidence and delay Go-Live cutovers for enterprise finance teams.

## Repository Structure and Page Objects
All browser tests live under `tests/e2e/` and are split into two layers:
- **Page Object Model (POM) classes** in `tests/e2e/pages/` wrap selectors and user
  workflows such as creating a chargeback dispute, approving an accrual batch, or
  filtering the ERP Quarantine Console.
- **Spec files** in `tests/e2e/specs/` express business assertions without touching raw
  CSS or DOM internals. If a button label or layout wrapper changes, engineers update
  only one Page Object file instead of dozens of test specs.

## Selector and Locator Strategy
1. Prefer explicit `data-testid` attributes (`page.get_by_test_id("submit-accrual")`)
   followed by accessible role selectors (`get_by_role("button", name="Approve")`).
2. Never write fragile CSS chains (`div > span:nth-child(3)`) or XPath expressions
   coupled to layout wrappers or Tailwind utility classes.
3. Require every new interactive control in the NorthStar Rev UI to ship with a stable
   `data-testid` before the pull request passes frontend code review.

## Waiting and Determinism Rules
- Strictly prohibit fixed sleeps (`wait_for_timeout(3000)`). Instead, wait on explicit
  UI states (`expect(locator).to_be_visible()`) or specific API responses
  (`page.wait_for_response("**/api/v2/accruals**")`).
- Start every test with an isolated authenticated storage state or fresh API-seeded
  record so tests never depend on execution order or mutate shared customer rows.
- Run all browser assertions in UTC timezone (`timezone_id="UTC"`) and fixed locale
  (`en-US`) to prevent date-boundary and currency-formatting failures around month-end.

## CI Execution, Artifacts, and Flake Policy
- Pull-request smoke checks run headless Chromium across **4 parallel CI shards** and
  must finish in under **8 minutes**. Full nightly regression adds WebKit and Firefox.
- Configure Playwright to capture `trace="retain-on-failure"`,
  `screenshot="only-on-failure"`, and `video="retain-on-failure"` so PS QA engineers
  can diagnose failures offline using `playwright show-trace`.
- Enable at most `retries=1` in CI; local development runs with `retries=0` so timing
  bugs surface immediately during authoring.
- **48-Hour Flake Quarantine Policy**: Any test that fails intermittently twice in 7
  calendar days must be tagged `@quarantine` with a linked Jira/PS ticket and either
  repaired or deleted within **48 business hours**.

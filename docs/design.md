# Unsum: design

## What it is for

Someone with stocks and options in more than one brokerage account cannot see, in one place, what they
are really exposed to. Each broker shows its own total, options are shown at their premium rather than
the shares they behave like, and no screen says how a number was made.

Unsum reads the CSV files brokers already export, adds the accounts together, and lets every number be
taken apart until it reaches a line in one of those files.

## Rules

1. **Every figure has a working.** The API returns a figure as a tree. Each node says how it was made
   from its children, and `engine/trace.py` can redo the arithmetic. A tree that does not add up is a bug.
2. **No silent repair.** A row that fails a check is held back, named, and left out of the totals until
   the person fixes or dismisses it.
3. **Assumptions are labelled.** A default volatility or rate appears in the working as an assumption.
4. **Money is `Decimal`.** Floats appear only inside the Black-Scholes functions.
5. **It runs at no cost.** Prices come from the imported file. Live sources are optional.

## Shape

```
frontend/   React and TypeScript. Holds no financial logic; it renders what the API returns.
backend/
  unsum/engine/     Pure functions: positions, options, exposure, scenarios, limits, changes, traces.
  unsum/importing/  CSV reading, column matching, option symbols, row checks.
  unsum/sources/    SEC (industry), Treasury (rates), Tiingo (prices, with the person's own key).
  unsum/api/        HTTP routes, sessions, tokens.
  unsum/guard.py    Limits on requests per visitor and on their size, checked before anything else runs.
  unsum/assistant.py  The MCP server. Each tool asks the API, passing on the caller's token.
  unsum/site.py     Serves the built website, so one container is the whole product.
```

The sample portfolio goes through the same importer and engine as a real one, held in memory, so it
works with no database and no account. It covers twelve month ends, so the history chart and the changes
page have something real to work on. The site says once, beside the account, that it is invented.

## Choices

| Choice | Instead of | Why |
|---|---|---|
| Solve volatility from the option's own price | One fixed 30% for every option | Delta depends on it, and the price is already in the file |
| Leave out an option with no share price | Using its premium as its exposure | The premium can be far from the real exposure |
| Hold a row whose value disagrees with quantity x price | Trusting either number | Bonds and odd multipliers show up this way |
| Recovery code at sign-up | Emailed reset links | Needs no paid email service |
| MCP tools call the API | Tools with their own access to the data | One set of rules about who can see what, tested once |
| One container | Separate hosting for the site and the API | It can move to any host |
| Working returned by the API | Working rebuilt in the browser | One implementation, and it can be tested |

## Limits

Being used too much should make Unsum pause, never cost money. No paid service is called, and prices are fetched
with each person's own key.

- **In memory, in `guard.py`:** requests per visitor per minute for every API and MCP route, request size, and wrong
  tokens. A request with no login, or with a token that cannot be real, is refused without opening a database
  connection.
- **In the database:** failed logins, new accounts a day (per address and in all), imports an hour, rows a day from
  one address, updates an hour and a day in all, and how much each person and everyone together can store.

Emails are not checked, because sending mail needs a paid or rate-limited service. Someone with many addresses could
therefore still fill the space that new accounts share, over days. The last quarter is kept for accounts older than a
week. If it ever happens, the fix is to delete those accounts.

The counts in memory belong to one process. Running several copies multiplies those limits by the number of copies.
The limits in the database are shared.

## Not in this version

Placing trades, advice, forecasts, tax lots, currencies other than US dollars, and direct broker logins.

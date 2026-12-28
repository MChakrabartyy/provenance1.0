# Security

Layer: Access

## Who is trusted with what

| Who | Can do | Checked by |
| --- | --- | --- |
| A visitor | Read the [sample](sample.md) | [Guard](guard.md) |
| A token | Read one person's portfolio | [Accounts](accounts.md) |
| A logged-in person | Read and change their own | [Accounts](accounts.md), and every query names the user |
| A broker's file | Nothing. It is data, and cells cannot run as formulas in an export | [Importing](importing.md) |
| An outside source | Fill in a rate, a sector or a price | [Live data](live-data.md) |

## Why a visitor cannot spend the owner's money

No paid service is called and no paid key exists on the server. Prices use each person's own key. When a limit is reached
Unsum refuses and waits, so the worst case is a pause. Limits sit in three places:

1. **Per visitor, each minute:** the [guard](guard.md), before any work is done.
2. **Per person and per address, each hour or day:** imports, updates, new accounts and stored rows.
3. **For everyone:** accounts a day, updates a day, and total rows, so a free database is never overfilled.

## What is left

- Emails are not checked. Someone with many addresses could fill the space that new accounts share, over days. The last
  quarter is kept for accounts older than a week.
- Limits per visitor are only as good as the header the host uses for the visitor's address. Test it with a made-up value
  on every new host.
